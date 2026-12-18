"""Deterministic, source-linked facts only. External LLM commentary is intentionally disabled."""
from . import db,quality

def answer(question,model=None):
 fa=any('\u0600'<=c<='\u06ff' for c in question)
 q=question.strip().casefold()
 facts=[r for r in quality.current_rows() if q in {r['metric'].casefold(),r['en'].casefold(),r['fa'].casefold()}]
 if not facts:return dict(content='داده جاری معتبر یا شناسه دقیق شاخص در دسترس نیست.' if fa else 'No valid current data or exact metric ID.',sources=[],date=db.now(),uncertainty='insufficient_data',mode='deterministic')
 return dict(content='\n'.join(f"{r['fa'] if fa else r['en']}: {r['value']:.12g} {r['unit']} | {r['date']} | {r['source']}" for r in facts),sources=[r['sourceUrl'] for r in facts],date=db.now(),expiresAt=min(min(r['expiresAt'],r.get('comparisonExpiresAt',r['expiresAt'])) for r in facts),uncertainty='source observation; not independently guaranteed',mode='deterministic')
def analyses():return []
