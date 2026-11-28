import { cleanup,fireEvent,render,screen } from '@testing-library/react';
import { afterEach,expect,it } from 'vitest';
import { RetainedJsonPathComparison } from './RetainedJsonPathComparison';
afterEach(cleanup);
it('searches path names without hiding null versus missing or changing full evidence',()=>{
 render(<RetainedJsonPathComparison baselinePresent baseline={{'a/b':null,list:[false]}} inspectedPresent inspected={{list:[0]}}/>);
 expect(screen.getByText('/a~1b')).toBeTruthy();expect(screen.getByText('Baseline: null. Inspected: missing.')).toBeTruthy();
 fireEvent.change(screen.getByRole('searchbox',{name:'Search nested recorded JSON paths'}),{target:{value:' /LIST/0 '}});expect(screen.getByText('1 matching paths of 4 displayed paths.')).toBeTruthy();expect(screen.getByText('Baseline: boolean. Inspected: number.')).toBeTruthy();
 fireEvent.change(screen.getByRole('searchbox'),{target:{value:'absent'}});expect(screen.getByText('No displayed paths match this literal path search.')).toBeTruthy();
});
it('shows explicit truncated-search limits on large saved values',()=>{
 render(<RetainedJsonPathComparison baselinePresent baseline={Object.fromEntries(Array.from({length:250},(_,i)=>[String(i),i]))} inspectedPresent={false} inspected={undefined}/>);expect(screen.getByRole('status').textContent).toContain('Path preview limited to 200 paths and 8 levels');expect(screen.getByText('200 matching paths of 200 displayed paths.')).toBeTruthy();
});
