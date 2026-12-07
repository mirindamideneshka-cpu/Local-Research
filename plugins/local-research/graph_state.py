"""Single-writer code-only Graphify refresh in external cache; existing graphs untouched."""
import hashlib, json, subprocess, time
from pathlib import Path
from read_tools import Reader, CODE

def prepare_graph(project, job_dir):
    from research import BASE, STORE, cfg, lock, write
    root = Path(project).resolve()
    registry_path = BASE / 'graph-projects.json'
    registry = json.loads(registry_path.read_text(encoding='utf-8')) if registry_path.is_file() else {}
    entry = next((v for k,v in registry.items() if Path(k).resolve() == root), None)
    if not entry:
        existing = root / 'graphify-out' / 'graph.json'
        if existing.is_file():
            info = {'path':str(existing),'freshness':'unknown; legacy graph read-only','scope':'legacy','mtime':existing.stat().st_mtime}
            write(Path(job_dir) / 'graph-pointer.json', info)
            return info
        return {'freshness':'unavailable; scope not enrolled'}
    conf = cfg()
    graph_worker = conf.get('graph_worker')
    if not graph_worker:
        return {'freshness': 'unavailable; graph_worker is not configured'}
    reader = Reader(root, conf, job_dir)
    paths = []
    for scope in entry['scope']:
        paths.extend(p for p in reader.files(scope) if p.suffix.lower() in CODE)
    paths = sorted(set(paths))
    if len(paths) > 200:
        raise ValueError('graph scope exceeds 200 files; parent must narrow enrollment')
    digest = hashlib.sha256()
    for p in paths:
        digest.update(str(p).encode()); digest.update(p.read_bytes())
    stamp = digest.hexdigest()
    ident = hashlib.sha256(str(root).lower().encode()).hexdigest()[:20]
    out = STORE / 'graphs' / ident
    out.mkdir(parents=True,exist_ok=True)
    meta_path = out / 'meta.json'
    with lock(out / 'graph.lock', 120):
        meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
        if meta.get('source_hash') != stamp or not (out / 'graph.json').exists():
            manifest = out / 'input.json'
            write(manifest, {'files':[str(p) for p in paths], 'out':str(out), 'root':str(root)})
            p = subprocess.run([conf['graphify_python'], graph_worker, str(manifest)], cwd=root, capture_output=True, timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
            if p.returncode:
                raise RuntimeError('Graphify refresh failed; see graph worker output')
            meta={'path':str(out/'graph.json'),'source_hash':stamp,'updated':time.time(),'scope':entry['scope'],'freshness':'current at research start','kind':'code AST only; scoped, not entire project'}
            write(meta_path,meta)
    write(Path(job_dir) / 'graph-pointer.json', meta)
    return meta
