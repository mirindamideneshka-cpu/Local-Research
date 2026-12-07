"""Explainable local-model routing. No inference, source reads, or network calls."""
import re

LEVELS = {'low': 0, 'medium': 1, 'high': 2}
PROFILE_KEYS = ('reasoning_depth','search_breadth','tool_intensity','ambiguity',
                'cross_subsystem_complexity','evidence_volume','expected_research_duration','time_sensitivity')
TASK_CLASSES = {'lookup','causal_bug','cross_layer_bug','concurrency','lifecycle','broad_audit',
                'config_audit','dependency_audit','data_flow','references','exploratory'}

CAUSAL = re.compile(r'(?i)\b(why|root cause|причин|почему|bug|ошиб|race|concurr|deadlock|lifecycle|state|render|flow|цепоч|interact|гипотез)')
BROAD = re.compile(r'(?i)\b(all|every|entire|exhaust|audit|wide|broad|все|кажд|аудит|полный|dependency|dependencies|зависим|реализац|inconsisten|несоглас)')
FAST = re.compile(r'(?i)\b(find|locate|where|reference|definition|setting|symbol|найди|где|ссылк|настройк|символ)')
CONCURRENCY = re.compile(r'(?i)\b(race|deadlock|thread|coroutine|concurr|поток|корутин|гонк)')
LIFECYCLE = re.compile(r'(?i)\b(lifecycle|dispose|resume|pause|register|unregister|жизненн.*цикл)')
CONFIG = re.compile(r'(?i)\b(config|gradle|manifest|setting|dependency|dependencies|конфиг|настройк|зависим)')
FLOW = re.compile(r'(?i)\b(data.?flow|control.?flow|pipeline|цепоч|поток данных)')

def _level(value, default='medium'):
    if isinstance(value, int): return max(0,min(2,value))
    return LEVELS.get(str(value).lower(), LEVELS[default])

def classify(question, supplied=None, seed_query=None, seed_paths=None):
    """Create a bounded, readable task profile; caller overrides are validated."""
    q=' '.join(str(question).split())
    causal=bool(CAUSAL.search(q)); broad=bool(BROAD.search(q)); simple=bool(FAST.search(q))
    profile={
        'reasoning_depth': 2 if causal else (0 if simple and len(q)<240 else 1),
        'search_breadth': 2 if broad else (0 if seed_query and seed_paths else 1),
        'tool_intensity': 2 if broad else (0 if simple and seed_query else 1),
        'ambiguity': 2 if causal and not seed_query else (0 if simple else 1),
        'cross_subsystem_complexity': 2 if causal and any(x in q.lower() for x in (' → ','->','between','между','subsystem','framework','render')) else (1 if causal else 0),
        'evidence_volume': 2 if broad else 1,
        'expected_research_duration': 2 if causal or broad else 0,
        'time_sensitivity': 2 if re.search(r'(?i)\b(urgent|quick|fast|срочно|быстро)\b',q) else 0,
    }
    supplied=supplied or {}
    unknown=set(supplied)-set(PROFILE_KEYS)
    if unknown: raise ValueError('unknown research_profile keys: '+', '.join(sorted(unknown)))
    for key,value in supplied.items(): profile[key]=_level(value)
    if CONCURRENCY.search(q): task_class='concurrency'
    elif LIFECYCLE.search(q): task_class='lifecycle'
    elif broad and CONFIG.search(q): task_class='config_audit'
    elif broad: task_class='broad_audit'
    elif FLOW.search(q): task_class='data_flow'
    elif causal and profile['cross_subsystem_complexity']>=1: task_class='cross_layer_bug'
    elif causal: task_class='causal_bug'
    elif CONFIG.search(q): task_class='dependency_audit'
    elif simple and re.search(r'(?i)reference|ссылк',q): task_class='references'
    elif simple: task_class='lookup'
    else: task_class='exploratory'
    return task_class,profile

def _history_adjustments(history, task_class, candidates, minimum, time_sensitivity=0):
    out={m:0.0 for m in candidates}; reasons={m:[] for m in candidates}
    for model in candidates:
        rows=[r for r in history if r.get('model')==model and r.get('task_class')==task_class and r.get('event')=='feedback']
        if len(rows)>=minimum:
            quality=sum(r.get('result_quality',0)/5 for r in rows)/len(rows)
            useful=sum(1 if r.get('parent_used_result') else 0 for r in rows)/len(rows)
            rejected=sum(r.get('rejected_findings',0) for r in rows)/max(1,sum(r.get('verified_findings',0)+r.get('rejected_findings',0) for r in rows))
            out[model]+=.75*(quality-.5)+.3*(useful-.5)-.25*rejected
            reasons[model].append(f'{len(rows)} verified feedback records adjust score {out[model]:+.2f}')
        runs=[r for r in history if r.get('model')==model and r.get('task_class')==task_class and r.get('event')=='completed']
        if len(runs)>=minimum:
            reliability=sum(1 if r.get('tool_errors',0)==0 and r.get('verified_findings',0)>0 else 0 for r in runs)/len(runs)
            density=sum(r.get('verified_findings',0)/max(1,r.get('tool_calls',0)) for r in runs)/len(runs)
            avg_duration=sum(r.get('duration_sec',300) for r in runs)/len(runs)
            speed_penalty=min(.25,avg_duration/1200*(.05+.035*time_sensitivity))
            technical=.18*(reliability-.5)+.07*min(1,density)-speed_penalty
            out[model]+=technical;reasons[model].append(f'{len(runs)} technical runs adjust score {technical:+.2f}')
    return out,reasons

def auto_models(conf, exclude=()):
    """Return approved Ollama models that can participate in AUTO routing."""
    approved = set(conf['allowed_models'])
    return {
        model: policy for model, policy in conf['model_registry'].items()
        if model in approved and model not in exclude
        and policy.get('backend', 'ollama') == 'ollama'
    }


def route(conf, question, mode='auto', model=None, task_class='auto', profile=None, history=None, exclude=None, loaded=None):
    """Return selected model and an auditable decision. Availability is checked by caller."""
    registry=conf['model_registry']; aliases=conf.get('model_aliases', {}); history=history or []; exclude=set(exclude or [])
    if model: mode=model
    if mode != 'auto' and mode not in aliases and mode not in registry:
        raise ValueError(f"mode must be auto, {', '.join(aliases)}, or an approved exact model ID")
    inferred,features=classify(question,profile)
    chosen_class=inferred if task_class=='auto' else task_class
    if chosen_class not in TASK_CLASSES: raise ValueError('unknown task_class')
    if mode!='auto':
        selected=aliases.get(mode,mode)
        if selected not in registry or selected not in conf['allowed_models']:
            raise ValueError('manual model is not approved in the local registry')
        return {'selected_model':selected,'requested_mode':mode,'tier':registry[selected]['tier'],'task_class':chosen_class,'profile':features,'confidence':1.0,'reasons':['manual override'],'scores':{selected:1.0},'history_samples':0}
    fast_score=(2-features['reasoning_depth'])+(2-features['search_breadth'])+(2-features['ambiguity'])+features['time_sensitivity']
    deep_score=features['reasoning_depth']+features['search_breadth']+features['ambiguity']+features['cross_subsystem_complexity']
    eligible = auto_models(conf, exclude)
    if not eligible:
        raise ValueError('AUTO requires an approved Ollama model other than any model already tried')

    tiers = {model: policy['tier'] for model, policy in eligible.items()}
    fast = [model for model, tier in tiers.items() if tier == 'fast']
    deep = [model for model, tier in tiers.items() if tier in ('deep_causal', 'deep_broad')]
    lookup = fast_score >= 5 and deep_score <= 3
    candidates = ((fast or deep) if lookup else (deep or fast)) or list(eligible)
    priors = {
        'fast': (fast_score / 8, 'fast prior from the bounded lookup profile'),
        'deep_causal': (
            .15 + .16 * features['reasoning_depth'] + .13 * features['ambiguity']
            + .14 * features['cross_subsystem_complexity'],
            'causal prior from reasoning, ambiguity and cross-subsystem complexity',
        ),
        'deep_broad': (
            .12 + .15 * features['search_breadth'] + .12 * features['tool_intensity']
            + .13 * features['evidence_volume'],
            'broad prior from search breadth, tool intensity and evidence volume',
        ),
    }
    scores = {}
    reasons = {}
    for model in candidates:
        scores[model], reason = priors.get(tiers[model], (0, 'configured Ollama model'))
        reasons[model] = [reason]
    adjustments,hreasons=_history_adjustments(history,chosen_class,candidates,conf.get('router_min_history',3),features['time_sensitivity'])
    for m in candidates:scores[m]=scores.get(m,0)+adjustments[m];reasons[m]+=hreasons[m]
    for m in candidates:
        if m in (loaded or []):scores[m]+=.03;reasons[m].append('already loaded locally (+0.03 weak tie-breaker)')
    selected=max(candidates,key=lambda m: (scores[m], tiers[m] == 'deep_causal'))
    other=max((scores[m] for m in candidates if m!=selected),default=scores[selected]-.5)
    relevant=sum(1 for r in history if r.get('task_class')==chosen_class and r.get('model')==selected and r.get('event') in ('completed','feedback'))
    confidence=min(.95,.58+min(.22,max(0,scores[selected]-other)*.3)+min(.12,relevant*.02))
    tier = 'fast' if lookup and tiers[selected] == 'fast' else 'deep'
    return {'selected_model':selected,'requested_mode':'auto','tier':tier,'task_class':chosen_class,'profile':features,'confidence':round(confidence,2),'reasons':reasons[selected],'scores':{m:round(scores[m],3) for m in candidates},'history_samples':relevant}
