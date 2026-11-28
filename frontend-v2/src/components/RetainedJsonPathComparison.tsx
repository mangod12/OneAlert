import { useState } from 'react';
import { retainedJsonPaths } from '../utils/retainedJsonPaths';

export function RetainedJsonPathComparison({ baselinePresent, baseline, inspectedPresent, inspected }: { baselinePresent: boolean; baseline: unknown; inspectedPresent: boolean; inspected: unknown }) {
  const [search, setSearch] = useState('');
  const result = retainedJsonPaths(baselinePresent, baseline, inspectedPresent, inspected);
  const paths = result.paths.filter(item => (item.pointer || '(root)').toLowerCase().includes(search.trim().toLowerCase()));
  const value = (present: boolean, value: unknown) => !present ? 'Not recorded' : value !== null && typeof value === 'object' ? Array.isArray(value) ? `Array (${value.length} items)` : `Object (${Object.keys(value).length} keys)` : JSON.stringify(value);
  return <section aria-label="Nested recorded JSON path comparison" className="min-w-0 space-y-2 rounded border border-surface-600 p-2">
    <p className="font-semibold text-surface-100">Nested recorded JSON paths</p>
    <p className="text-surface-400">Paths are relative JSON Pointers within this compared field. The root is the whole field; / separates keys, ~1 means / and ~0 means ~. Array positions are zero-based, not event IDs. Missing paths differ from recorded null. This shows recorded presence, types and scalar values, not event identity, chronology or a threat verdict.</p>
    <label className="block text-surface-300">Search recorded JSON paths<input type="search" aria-label="Search nested recorded JSON paths" maxLength={200} value={search} onChange={event => setSearch(event.target.value)} className="mt-1 min-h-9 w-full min-w-0 rounded border border-surface-600 bg-surface-950 px-2 text-surface-100" /></label>
    <p aria-live="polite" className="text-surface-300">{paths.length} matching paths of {result.paths.length} displayed paths.</p>
    {result.truncated && <p role="status" className="text-warning">Path preview limited to 200 paths and 8 levels below the root. Search covers only this preview, not omitted paths. Full original values and compared-field downloads above are unchanged.</p>}
    <p className="text-surface-400">Containers show their recorded size, not a scalar or equality claim. Field downloads above still include the full original field on both sides, regardless of path search. This path preview sends no request.</p>
    {!paths.length && <p className="text-surface-300">No displayed paths match this literal path search.</p>}
    <div className="max-h-96 space-y-2 overflow-auto">{paths.map(item => <article key={item.pointer} className="min-w-0 rounded border border-surface-700 p-2"><p className="break-all font-mono text-surface-100">{item.pointer || '(root)'}</p><p className="text-surface-400">Baseline: {item.baselineType}. Inspected: {item.inspectedType}.</p><pre className="whitespace-pre-wrap break-all text-surface-300">Baseline: {value(item.baselinePresent, item.baseline)}{'\n'}Inspected: {value(item.inspectedPresent, item.inspected)}</pre></article>)}</div>
  </section>;
}


export function RetainedJsonPathBrowser(props: Parameters<typeof RetainedJsonPathComparison>[0]) {
  const [open, setOpen] = useState(false);
  return <details open={open} className="min-w-0 rounded border border-surface-700 p-2"><summary onClick={event => { event.preventDefault(); setOpen(!open); }} className="min-h-9 cursor-pointer py-2 text-primary-300">Browse nested recorded JSON paths</summary>{open && <RetainedJsonPathComparison {...props} />}</details>;
}
