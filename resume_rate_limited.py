"""Resume runs that a provider's HTTP 429 answers interrupted.

Example: python3 resume_rate_limited.py --workers 2 nvidia/nemotron-3.5-decision-8b
A 429 says that the provider is busy, not that the model answered wrongly. This runner measures
such rows again through the same jev call and waits between tries. The row keeps the timing of its
last call only; rate_limit_waits records how many 429 answers came before it.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
import subprocess
import time
import run_variants as rv

WAITS = [2, 5, 10, 20, 30, 60, 60, 60, 120, 120, 120, 300, 300]
base_invoke, base_needs_retry = rv.invoke, rv.needs_retry

def rate_limited(row): return not row.get('ok') and 'HTTP 429' in (row.get('err') or '')

def invoke(model, state, q, retries=1):
    row = base_invoke(model, state, q, retries)
    waits = 0
    while rate_limited(row) and waits < len(WAITS):
        time.sleep(WAITS[waits]); waits += 1
        row = base_invoke(model, state, q, retries)
    if waits: row['rate_limit_waits'] = waits
    return row

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('models', nargs='+', choices=list(rv.BY_ID))
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    rv.invoke = invoke
    rv.needs_retry = lambda row, model: rate_limited(row) or base_needs_retry(row, model)
    own, public = rv.own_items(), rv.public_items(50)
    version = subprocess.check_output([os.environ['JEV_BINARY'], '--version'], text=True).strip()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = [pool.submit(rv.evaluate, rv.BY_ID[m], own, public, version) for m in args.models]
        for job in as_completed(jobs):
            try: print(job.result(), flush=True)
            except Exception as err: print(f'RUN ERROR: {err}', flush=True)

if __name__ == '__main__': main()
