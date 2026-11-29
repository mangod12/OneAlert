import { useState } from 'react';
import { retainedJsonPaths } from '../utils/retainedJsonPaths';

export function RetainedJsonPathComparison({ baselinePresent, baseline, inspectedPresent, inspected }: { baselinePresent: boolean; baseline: unknown; inspectedPresent: boolean; inspected: unknown }) {
  const [search, setSearch] = useState('');
  const [focus, setFocus] = useState('all');
  const [target, setTarget] = useState('paths');
  const [page, setPage] = useState(1);
  const result = retainedJsonPaths(baselinePresent, baseline, inspectedPresent, inspected);
  const scalarPair = (item: (typeof result.paths)[number]) => item.baselinePresent && item.inspectedPresent && !['object', 'array'].includes(item.baselineType) && !['object', 'array'].includes(item.inspectedType);
  const matchesFocus = (item: (typeof result.paths)[number], selected: string) => selected === 'all' || (selected === 'baseline' ? item.baselinePresent && !item.inspectedPresent : selected === 'inspected' ? !item.baselinePresent && item.inspectedPresent : selected === 'both' ? item.baselinePresent && item.inspectedPresent : selected === 'scalarChanged' || selected === 'scalarSame' ? scalarPair(item) && ((JSON.stringify(item.baseline) === JSON.stringify(item.inspected)) === (selected === 'scalarSame')) : item.baselinePresent && item.inspectedPresent && item.baselineType !== item.inspectedType);
  const needle = search.trim().toLowerCase();
  const searchableScalar = (present: boolean, value: unknown) => !present ? 'Not recorded' : value !== null && typeof value === 'object' ? '' : JSON.stringify(value) ?? '';
  const paths = result.paths.filter(item => matchesFocus(item, focus) && (!needle || [...(target === 'paths' || target === 'all' ? [item.pointer || '(root)'] : []), ...(target === 'baseline' || target === 'all' ? [searchableScalar(item.baselinePresent, item.baseline)] : []), ...(target === 'inspected' || target === 'all' ? [searchableScalar(item.inspectedPresent, item.inspected)] : [])].some(text => text.toLowerCase().includes(needle))));
  const pages = Math.max(1, Math.ceil(paths.length / 20));
  const currentPage = Math.min(page, pages);
  const value = (present: boolean, value: unknown) => !present ? 'Not recorded' : value !== null && typeof value === 'object' ? Array.isArray(value) ? `Array (${value.length} items)` : `Object (${Object.keys(value).length} keys)` : JSON.stringify(value);
  return <section aria-label="Nested recorded JSON path comparison" className="min-w-0 space-y-2 rounded border border-surface-600 p-2">
    <p className="font-semibold text-surface-100">Nested recorded JSON paths</p>

    <p className="text-surface-400">Saved JSON only. Missing is not null. Search and focus cover a bounded preview; original field downloads stay complete.</p>
    <label className="block text-surface-300">Search recorded JSON paths<input type="search" aria-label="Search nested recorded JSON paths" maxLength={200} value={search} onChange={event => { setSearch(event.target.value); setPage(1); }} className="mt-1 min-h-9 w-full min-w-0 rounded border border-surface-600 bg-surface-950 px-2 text-surface-100" /></label>
    <label className="block text-surface-300">Search nested comparison in<select aria-label="Nested recorded JSON search target" value={target} onChange={event => { setTarget(event.target.value); setPage(1); }} className="mt-1 block min-h-9 w-full min-w-0 rounded border border-surface-600 bg-surface-950 px-2 text-surface-100"><option value="paths">Path names only</option><option value="baseline">Baseline scalars only</option><option value="inspected">Inspected scalars only</option><option value="all">Paths and both scalar values</option></select></label>

    <label className="block text-surface-300">Recorded path presence and type<select aria-label="Nested recorded JSON path focus" value={focus} onChange={event => { setFocus(event.target.value); setPage(1); }} className="mt-1 block min-h-9 w-full min-w-0 rounded border border-surface-600 bg-surface-950 px-2 text-surface-100">{[['all','All preview paths'],['baseline','Baseline-only paths'],['inspected','Inspected-only paths'],['both','Present on both sides'],['type','Different recorded types'],['scalarChanged','Different scalar values'],['scalarSame','Same scalar values']].map(([key,label]) => <option key={key} value={key}>{label} ({result.paths.filter(item => matchesFocus(item,key)).length})</option>)}</select></label>

    {(search || focus !== 'all' || target !== 'paths') && <button type="button" onClick={() => { setSearch(''); setFocus('all'); setTarget('paths'); setPage(1); }} className="min-h-9 rounded border border-surface-600 px-3 py-2 text-primary-300">Reset nested path review</button>}
    <p aria-live="polite" className="text-surface-300">{paths.length} matching paths of {result.paths.length} displayed paths.</p>
    {result.truncated && <p role="status" className="text-warning">Path preview limited to 200 paths and 8 levels below the root. Search covers only this preview, not omitted paths. Full original values and compared-field downloads above are unchanged.</p>}

    <details className="rounded border border-surface-700 p-2"><summary className="min-h-9 cursor-pointer py-2 text-primary-300">Path notation, search and preview limits</summary><div className="space-y-2"><p className="text-surface-400">Paths are relative JSON Pointers within this compared field. The root is the whole field; / separates keys, ~1 means / and ~0 means ~. Array positions are zero-based, not event IDs. Missing paths differ from recorded null. This shows recorded presence, types and scalar values, not event identity, chronology or a threat verdict.</p><p className="text-surface-400">Scalar search uses literal case-insensitive JSON text, including null, booleans and numbers. Missing matches Not recorded. Containers are not searched as JSON blobs; use their displayed child paths within preview limits. Changing target preserves text and focus, resets only path page. Original field downloads remain complete.</p><p className="text-surface-400">Focus counts use this bounded preview before path search, including root and container paths. Different types requires presence on both sides; missing is not a type change. Scalar value focuses require a scalar on both sides, preserve JSON types and exclude missing paths and containers. Same scalar values is not event identity or a threat verdict. Presence does not mean equal values. Swapping comparison sides keeps focus selected and follows the new side roles.</p><p className="text-surface-400">Containers show their recorded size, not a scalar or equality claim. Field downloads above still include the full original field on both sides, regardless of path search. This path preview sends no request.</p><p className="text-surface-400">Pages cover all matching paths in this bounded preview, in original traversal order. Search and focus apply before paging. Page changes do not alter original values, comparison sides or downloads.</p></div></details>
    {!paths.length && <p className="text-surface-300">No displayed paths match this path search and focus.</p>}
    {paths.length > 0 && <section aria-label="Nested recorded JSON path pages" className="space-y-2">
      <p aria-live="polite" className="text-surface-300">Path page {currentPage} of {pages}. Showing matching paths {(currentPage - 1) * 20 + 1} through {Math.min(currentPage * 20, paths.length)} of {paths.length}.</p>

      {pages > 1 && <div className="flex flex-wrap gap-2">{[['First',1],['Previous',currentPage - 1],['Next',currentPage + 1],['Last',pages]].map(([label, destination]) => <button key={label} type="button" disabled={Number(destination) < 1 || Number(destination) > pages || Number(destination) === currentPage} onClick={() => setPage(Number(destination))} className="min-h-9 rounded border border-surface-600 px-3 py-2 text-primary-300 disabled:opacity-40">{label} nested path page</button>)}</div>}
    </section>}
    <div className="max-h-96 space-y-2 overflow-auto">{paths.slice((currentPage - 1) * 20, currentPage * 20).map(item => <article key={item.pointer} className="min-w-0 rounded border border-surface-700 p-2"><p className="break-all font-mono text-surface-100">{item.pointer || '(root)'}</p><p className="text-surface-400">Baseline: {item.baselineType}. Inspected: {item.inspectedType}.</p><pre className="whitespace-pre-wrap break-all text-surface-300">Baseline: {value(item.baselinePresent, item.baseline)}{'\n'}Inspected: {value(item.inspectedPresent, item.inspected)}</pre></article>)}</div>
  </section>;
}


export function RetainedJsonPathBrowser(props: Parameters<typeof RetainedJsonPathComparison>[0]) {
  const [open, setOpen] = useState(false);
  return <details open={open} className="min-w-0 rounded border border-surface-700 p-2"><summary onClick={event => { event.preventDefault(); setOpen(!open); }} className="min-h-9 cursor-pointer py-2 text-primary-300">Browse nested recorded JSON paths</summary>{open && <RetainedJsonPathComparison {...props} />}</details>;
}
