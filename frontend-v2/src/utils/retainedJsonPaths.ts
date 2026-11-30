export interface RetainedJsonPath {
  pointer: string;
  baselinePresent: boolean;
  inspectedPresent: boolean;
  baseline: unknown;
  inspected: unknown;
  baselineType: string;
  inspectedType: string;
}
const type = (present: boolean, value: unknown): string => !present ? 'missing' : value === null ? 'null' : Array.isArray(value) ? 'array' : typeof value;
const container = (value: unknown): value is Record<string, unknown> => value !== null && typeof value === 'object';

// Inputs are saved JSON. Limits bound visible paths, not the original evidence.
export function retainedJsonPaths(baselinePresent: boolean, baseline: unknown, inspectedPresent: boolean, inspected: unknown) {
  const paths: RetainedJsonPath[] = [];
  let truncated = false;
  const visit = (pointer: string, leftPresent: boolean, left: unknown, rightPresent: boolean, right: unknown, depth: number) => {
    if (paths.length >= 200) { truncated = true; return; }
    paths.push({ pointer, baselinePresent: leftPresent, inspectedPresent: rightPresent, baseline: left, inspected: right, baselineType: type(leftPresent, left), inspectedType: type(rightPresent, right) });
    const keys = [...new Set([...(leftPresent && container(left) ? Object.keys(left) : []), ...(rightPresent && container(right) ? Object.keys(right) : [])])];
    if (depth >= 8 && keys.length) { truncated = true; return; }
    for (const key of keys) {
      if (paths.length >= 200) { truncated = true; break; }
      const lp = leftPresent && container(left) && Object.hasOwn(left, key), rp = rightPresent && container(right) && Object.hasOwn(right, key);
      visit(pointer + '/' + key.replace(/~/g, '~0').replace(/\//g, '~1'), lp, lp ? left[key] : undefined, rp, rp ? right[key] : undefined, depth + 1);
    }
  };
  visit('', baselinePresent, baseline, inspectedPresent, inspected, 0);
  return { paths, truncated };
}


export interface RetainedJsonPathReview {
  branch?: string;
  order?: string;
  type?: string;
  typeSide?: string;
  transition?: string;
  search: string;
  target: string;
  focus: string;
  paths: RetainedJsonPath[];
  previewTotal: number;
  truncated: boolean;
}

// Only displayed matches are exported. Containers never pull in hidden child values.
export function retainedJsonPathReview(review: RetainedJsonPathReview) {
  const side = (present: boolean, value: unknown, recordedType: string) => ({ present, type: recordedType,
    ...(present && container(value) ? { container_size: Object.keys(value).length } : present ? { scalar: value } : {}) });
  return { inspection: { search: review.search, search_target: review.target, focus: review.focus, branch: review.branch ?? '', order: review.order ?? 'retained', type: review.type ?? 'all', type_side: review.typeSide ?? 'either', type_transition: review.transition ?? 'all' },
    preview_path_count: review.previewTotal, matching_path_count: review.paths.length, preview_truncated: review.truncated,
    paths: review.paths.map(item => ({ pointer: item.pointer, baseline: side(item.baselinePresent, item.baseline, item.baselineType), inspected: side(item.inspectedPresent, item.inspected, item.inspectedType),
      ...(item.baselinePresent && item.inspectedPresent && container(item.baseline) && container(item.inspected) && Array.isArray(item.baseline) === Array.isArray(item.inspected)
        ? { container_size_change: { kind: Array.isArray(item.baseline) ? 'array' : 'object', baseline_size: Object.keys(item.baseline).length, inspected_size: Object.keys(item.inspected).length, difference: Object.keys(item.inspected).length - Object.keys(item.baseline).length } } : {}) })) };
}
