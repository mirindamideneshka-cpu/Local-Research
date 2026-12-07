"""Capability-limited read tools: model arguments never become shell commands."""
import asyncio, contextlib, hashlib, json, os, re, subprocess
from datetime import timedelta
from pathlib import Path

DENY = {'.git', '.codex', '.obsidian', '.venv', 'venv', 'node_modules', 'dist', 'build', 'target', '__pycache__', '.cache', '.serena'}
SENSITIVE = re.compile(r'(^\.env($|\.)|secret|credential|^auth\.json$|^id_(rsa|ed25519)$|\.(pem|key|p12|pfx|gguf|safetensors|sqlite|db)$)', re.I)
TOKEN = re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY|sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[A-Z0-9]{16}|(?i:(?:api[_-]?key|access[_-]?token|password|client[_-]?secret)["\x27]?\s*[=:]\s*["\x27]?[A-Za-z0-9_+/=-]{12,})')
CODE = {'.py', '.ts', '.tsx', '.js', '.jsx', '.c', '.cpp', '.h', '.cs', '.go', '.rs', '.java', '.kt', '.swift'}

def clean(text):
    return TOKEN.sub('[REDACTED]', str(text))

def execute(argv, root, timeout=20, data=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_OPTIONAL_LOCKS='0', GIT_TERMINAL_PROMPT='0', PYTHONUTF8='1')
    p = subprocess.run(argv, cwd=root, env=env, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if p.returncode not in (0, 1):
        raise ValueError('read tool failed: ' + clean(p.stderr.decode(errors='replace'))[:300])
    return p.stdout.decode('utf-8', errors='replace')

class Reader:
    def __init__(self, root, config, job_dir):
        self.root = Path(root).resolve()
        self.cfg = config
        self.job = Path(job_dir)
        self.stack = contextlib.AsyncExitStack()
        self.serena = None
        self.evidence = []
        self.observed_files = {}
        self.disabled_tools = set()

    def observe(self, target):
        rel=target.relative_to(self.root).as_posix()
        if rel not in self.observed_files:
            raw=target.read_bytes()
            self.observed_files[rel]={'start_sha256':hashlib.sha256(raw).hexdigest(),'start_size':len(raw)}

    def path(self, value, file=False, track=True):
        p = Path(value)
        if p.is_absolute() or '..' in p.parts or ':' in str(value) or any(x.lower() in DENY or SENSITIVE.search(x) for x in p.parts):
            raise ValueError('path not allowed')
        unresolved = self.root / p
        for part in [unresolved, *unresolved.parents]:
            if part == self.root.parent:
                break
            if part.is_symlink() or (hasattr(part, 'is_junction') and part.is_junction()):
                raise ValueError('symlink/junction not allowed')
        target = unresolved.resolve()
        if not target.is_relative_to(self.root):
            raise ValueError('path outside project')
        if file and (not target.is_file() or target.stat().st_size > 1024*1024):
            raise ValueError('file missing or exceeds 1 MiB')
        if file and track:self.observe(target)
        return target

    def files(self, scope='.'):
        folder = self.path(scope)
        if folder.is_file():
            return [folder]
        # rg enumerates only; all content access goes through path() and size checks.
        lines = execute([self.cfg['rg'], '--files', '--hidden', '--glob', '!.git', '--', str(folder)], self.root).splitlines()
        found = []
        for name in lines:
            try:
                p = self.path(Path(name).relative_to(self.root).as_posix(), file=True, track=False)
                found.append(p)
            except (ValueError, OSError):
                continue
            if len(found) > 12000:
                raise ValueError('scope too broad; narrow directory')
        return found

    def text(self, path):
        raw = path.read_bytes()
        if b'\0' in raw:
            raise ValueError('binary files unavailable')
        return clean(raw.decode('utf-8', errors='replace'))

    async def semantic(self, args):
        if 'semantic' in self.disabled_tools:
            raise ValueError('Serena unavailable for this job after an earlier failure; use Graphify/search/read')
        action = args.get('action', 'symbol')
        mapping = {'symbol': 'find_symbol', 'references': 'find_referencing_symbols', 'overview': 'get_symbols_overview', 'implementations': 'find_implementations'}
        if action not in mapping:
            raise ValueError('unknown semantic action')
        path = self.path(args['path'], file=True).relative_to(self.root).as_posix()
        if not self.serena:
            project_config = self.root / '.serena' / 'project.yml'
            if project_config.exists():
                import yaml
                settings = yaml.safe_load(project_config.read_text(encoding='utf-8')) or {}
                if settings.get('activation_command'):
                    raise ValueError('Serena project activation command is not allowed in scout mode')
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client
            err = self.stack.enter_context((self.job / 'serena.log').open('a', encoding='utf-8'))
            params = StdioServerParameters(command=self.cfg['serena'], args=['start-mcp-server', '--project', str(self.root), '--context', 'codex', '--mode', 'planning', '--mode', 'no-memories', '--enable-web-dashboard', 'false'], env={**os.environ, 'PYTHONUTF8': '1'})
            streams = await self.stack.enter_async_context(stdio_client(params, errlog=err))
            self.serena = await self.stack.enter_async_context(ClientSession(*streams, read_timeout_seconds=timedelta(seconds=45)))
            await self.serena.initialize()
        kwargs = {'relative_path': path, 'max_answer_chars': 4200}
        if action == 'symbol':
            kwargs.update(name_path_pattern=args['symbol'], include_body=bool(args.get('body', False)), depth=0)
        elif action in ('references', 'implementations'):
            kwargs['name_path'] = args['symbol']
        else:
            kwargs['depth'] = 1
        try:
            result = await self.serena.call_tool(mapping[action], kwargs)
        except Exception:
            self.disabled_tools.add('semantic')
            raise
        text = '\n'.join(c.text for c in result.content if hasattr(c, 'text'))
        if result.isError:
            self.disabled_tools.add('semantic')
            raise ValueError('Serena: ' + text[:300])
        if action == 'symbol':
            try:
                symbols = json.loads(text)
                formatted=[]
                for symbol in symbols:
                    loc=symbol['body_location']; first=loc['start_line']+1; last=loc['end_line']+1
                    formatted.append(f"{path}:{first}-{last} / {symbol['name_path']} (1-based lines)")
                    if symbol.get('body'):
                        formatted.extend(f'{path}:{i}: {line}' for i,line in enumerate(symbol['body'].splitlines(),first))
                return '\n'.join(formatted)
            except (ValueError,KeyError,TypeError):
                pass
        return text

    async def call(self, name, args):
        if name in ('search', 'files'):
            query = str(args['query'])
            if not query or len(query) > 160:
                raise ValueError('query length must be 1..160')
            scope = args.get('path', '.')
            mode = 'files' if name == 'files' else 'text'
            if mode not in ('text', 'files'):
                raise ValueError('only text/files mode')
            if mode == 'files' and self.path(scope).is_file():
                raise ValueError('mode=files searches filenames, not contents. This path is already a file; use mode=text.')
            matches = []
            for path in self.files(scope):
                rel = path.relative_to(self.root).as_posix()
                if mode == 'files':
                    if query.lower() in rel.lower():
                        matches.append(rel)
                else:
                    try:
                        for i, line in enumerate(self.text(path).splitlines(), 1):
                            if query.lower() in line.lower():
                                self.observe(path)
                                matches.append(f'{rel}:{i}: {line[:300]}')
                                if len(matches) >= 30:
                                    break
                    except ValueError:
                        continue
                if len(matches) >= 30:
                    break
            result = f'Search kind={mode}, scope={scope}, literal={query!r}\n' + ('\n'.join(matches) or 'No matches in this scope. This does not establish absence outside this search.')
            if len(matches) >= 30:
                result += '\n[30-result cap; narrow scope, not exhaustive]'
        elif name == 'read':
            path = self.path(args['path'], file=True)
            start = max(1, int(args.get('start', 1)))
            count = min(100, max(1, int(args.get('count', 50))))
            lines = self.text(path).splitlines()
            if args.get('tail'):
                start = max(1, len(lines)-count+1)
            result = '\n'.join(f'{path.relative_to(self.root).as_posix()}:{i+1}: {line[:350]}' for i, line in enumerate(lines[start-1:start-1+count], start-1))
        elif name == 'semantic':
            result = await self.semantic(args)
        elif name == 'git':
            op = args.get('action', 'status')
            commands = {'status': ['status', '--short', '--untracked-files=normal'], 'history': ['log', '-8', '--format=%h %ad %s', '--date=short'], 'diff': ['diff', '--no-ext-diff', '--no-textconv', '--stat'], 'checkpoints': ['for-each-ref', '--count=8', '--sort=-committerdate', '--format=%(refname) %(objectname:short) %(subject)', 'refs/agent-checkpoints/']}
            if op == 'blame':
                path = self.path(args['path'], file=True).relative_to(self.root).as_posix()
                start = max(1, int(args.get('start', 1)))
                command = ['blame', '--no-textconv', '-L', f'{start},{start+19}', '--', path]
            elif op in commands:
                command = commands[op]
                if op in ('history', 'diff') and args.get('path'):
                    command += ['--', self.path(args['path']).relative_to(self.root).as_posix()]
            else:
                raise ValueError('git action prohibited')
            result = execute([self.cfg['git'], '-c', 'core.fsmonitor=false', *command], self.root)
        elif name == 'graph':
            graph_path = self.job / 'graph-pointer.json'
            if not graph_path.exists():
                raise ValueError('No enrolled graph. Parent must configure graph scope; use semantic/search meanwhile.')
            pointer = json.loads(graph_path.read_text())
            if Path(pointer['path']).stat().st_size > 32*1024*1024:
                raise ValueError('graph exceeds 32 MiB; enroll narrower scope')
            graph = json.loads(Path(pointer['path']).read_text(encoding='utf-8'))
            q = str(args['query']).lower()
            nodes = graph.get('nodes', [])
            hits = [n for n in nodes if q in str(n.get('label', n.get('id', ''))).lower()][:8]
            ids = {n['id'] for n in hits}
            edges = [e for e in graph.get('edges', graph.get('links', [])) if e.get('source') in ids or e.get('target') in ids][:24]
            result = json.dumps({'graph_state': pointer, 'nodes': hits, 'edges': edges, 'note': 'AST graph edges may be inferred; check confidence. Bounded neighborhood, not exhaustive.'}, ensure_ascii=False)
        else:
            raise ValueError('tool not allowed')
        result = clean(result)
        remaining = self.cfg.get('max_evidence_chars',18000)-sum(len(e['output']) for e in self.evidence)
        if remaining < 200:
            raise ValueError('evidence budget exhausted; summarize existing findings')
        cap = min(self.cfg['max_output_chars'],remaining)
        if len(result) > cap:
            result = result[:cap] + '\n[output capped; narrow request]'
        eid = 'E' + str(len(self.evidence)+1)
        self.evidence.append({'id': eid, 'tool': name, 'args': args, 'output': result})
        return eid + '\n' + result

    async def close(self):
        await self.stack.aclose()

    def relevant_snapshot(self):
        rows=[]
        for rel,start in list(self.observed_files.items())[:16]:
            path=self.root/rel
            if not path.is_file():current=None;size=None
            else:
                raw=path.read_bytes();current=hashlib.sha256(raw).hexdigest();size=len(raw)
            rows.append({'path':rel,**start,'current_sha256':current,'current_size':size,'changed':current!=start['start_sha256']})
        return rows

    @property
    def relevant_files_capped(self):return len(self.observed_files)>16

def tool(name, description, props, required):
    return {'type': 'function', 'function': {'name': name, 'description': description, 'parameters': {'type': 'object', 'properties': props, 'required': required, 'additionalProperties': False}}}

S = {'type': 'string'}
I = {'type': 'integer'}
TOOLS = [
    tool('search', 'Search literal TEXT CONTENTS of files, case-insensitive, max 30 matching lines. path can be one file or a scoped directory.', {'query': S, 'path': S}, ['query']),
    tool('files', 'Find project FILE NAMES containing query, max 30 paths. Does not search file contents.', {'query': S, 'path': S}, ['query']),
    tool('read', 'Read up to 100 numbered lines of a project text file; start is 1-based.', {'path': S, 'start': I, 'count': I, 'tail': {'type':'boolean'}}, ['path']),
    tool('semantic', 'Serena/LSP symbol or references lookup in a known project file. symbol is required (empty for overview). Symbol bodies use numbered 1-based lines; raw references use zero-based LSP lines.', {'action': {'type':'string','enum':['symbol','references','overview','implementations']}, 'path': S, 'symbol': S, 'body': {'type':'boolean'}}, ['action','path','symbol']),
    tool('graph', 'Graphify bounded architecture/call/dependency neighborhood. Query symbol label.', {'query': S}, ['query']),
    tool('git', 'Read-only git status/history/diff-stat/blame/checkpoint refs; no arbitrary git commands.', {'action': {'type':'string','enum':['status','history','diff','blame','checkpoints']}, 'path': S, 'start': I}, ['action'])
]
