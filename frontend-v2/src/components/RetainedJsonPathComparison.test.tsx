import { cleanup,fireEvent,render,screen,within } from '@testing-library/react';
import { afterEach,expect,it,vi } from 'vitest';
import { RetainedJsonPathComparison } from './RetainedJsonPathComparison';
afterEach(cleanup);
it('searches path names without hiding null versus missing or changing full evidence',()=>{
 render(<RetainedJsonPathComparison baselinePresent baseline={{'a/b':null,list:[false]}} inspectedPresent inspected={{list:[0]}}/>);
 expect(screen.getByText('/a~1b')).toBeTruthy();expect(screen.getByText('Baseline: null. Inspected: missing.')).toBeTruthy();
 fireEvent.change(screen.getByRole('searchbox',{name:'Search nested recorded JSON paths'}),{target:{value:' /LIST/0 '}});expect(screen.getByText('1 matching paths of 4 displayed paths.')).toBeTruthy();expect(screen.getByText('Baseline: boolean. Inspected: number.')).toBeTruthy();
 fireEvent.change(screen.getByRole('searchbox'),{target:{value:'absent'}});expect(screen.getByText('No displayed paths match this path search and focus.')).toBeTruthy();
});
it('shows explicit truncated-search limits on large saved values',()=>{
 render(<RetainedJsonPathComparison baselinePresent baseline={Object.fromEntries(Array.from({length:250},(_,i)=>[String(i),i]))} inspectedPresent={false} inspected={undefined}/>);expect(screen.getByText(/Path preview limited to 200 paths and 8 levels/).textContent).toContain('Path preview limited to 200 paths and 8 levels');expect(screen.getByText('200 matching paths of 200 displayed paths.')).toBeTruthy();
});

it('combines full-preview presence and type counts with search and resets only path review',()=>{
 const {rerender}=render(<RetainedJsonPathComparison baselinePresent baseline={{left:null,changed:0,same:false}} inspectedPresent inspected={{right:0,changed:'0',same:true}}/>);
 const focus=screen.getByRole('combobox',{name:'Nested recorded JSON path focus'});expect(screen.getByRole('option',{name:'All preview paths (5)'})).toBeTruthy();expect(screen.getByRole('option',{name:'Different recorded types (1)'})).toBeTruthy();
 fireEvent.change(focus,{target:{value:'baseline'}});expect(screen.getByText('/left')).toBeTruthy();expect(screen.queryByText('/right')).toBeNull();
 fireEvent.change(screen.getByRole('searchbox'),{target:{value:'changed'}});expect(screen.getByText('No displayed paths match this path search and focus.')).toBeTruthy();expect(screen.getByRole('option',{name:'Baseline-only paths (1)'})).toBeTruthy();
 fireEvent.change(focus,{target:{value:'type'}});expect(screen.getByText('/changed')).toBeTruthy();
 fireEvent.change(screen.getByRole('searchbox'),{target:{value:''}});fireEvent.change(focus,{target:{value:'baseline'}});rerender(<RetainedJsonPathComparison baselinePresent baseline={{right:0,changed:'0',same:true}} inspectedPresent inspected={{left:null,changed:0,same:false}}/>);expect(screen.getByText('/right')).toBeTruthy();expect(screen.queryByText('/left')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Reset nested path review'}));expect((focus as HTMLSelectElement).value).toBe('all');expect(screen.getByText('5 matching paths of 5 displayed paths.')).toBeTruthy();
});

it('pages all bounded path matches and resets page on search and focus without altering inputs',()=>{
 const left=Object.fromEntries(Array.from({length:45},(_,i)=>[`key${String(i).padStart(2,'0')}`,i]));render(<RetainedJsonPathComparison baselinePresent baseline={left} inspectedPresent inspected={{key00:null}}/>);
 expect(screen.getByText('Path page 1 of 3. Showing matching paths 1 through 20 of 46.')).toBeTruthy();expect(screen.queryByText('/key44')).toBeNull();fireEvent.click(screen.getByRole('button',{name:'Last nested path page'}));expect(screen.getByText('/key44')).toBeTruthy();expect(screen.queryByText('/key00')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Previous nested path page'}));expect(screen.getByText('Path page 2 of 3. Showing matching paths 21 through 40 of 46.')).toBeTruthy();
 fireEvent.change(screen.getByRole('searchbox'),{target:{value:'key44'}});expect(screen.getByText('Path page 1 of 1. Showing matching paths 1 through 1 of 1.')).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Reset nested path review'}));fireEvent.click(screen.getByRole('button',{name:'Last nested path page'}));fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON path focus'}),{target:{value:'type'}});expect(screen.getByText('Path page 1 of 1. Showing matching paths 1 through 1 of 1.')).toBeTruthy();expect(screen.getByText('/key00')).toBeTruthy();expect(Object.keys(left).length).toBe(45);
 fireEvent.change(screen.getByRole('searchbox'),{target:{value:'no-match'}});expect(screen.queryByRole('region',{name:'Nested recorded JSON path pages'})).toBeNull();
});

it('targets paths or either scalar side without searching containers or confusing null with missing',()=>{
 render(<RetainedJsonPathComparison baselinePresent baseline={{label:'needle',nested:{secret:'needle'},empty:null,missing:false}} inspectedPresent inspected={{label:'other',nested:{secret:'safe'},empty:false}}/>);
 const search=screen.getByRole('searchbox'),target=screen.getByRole('combobox',{name:'Nested recorded JSON search target'});fireEvent.change(search,{target:{value:'needle'}});expect(screen.getByText('No displayed paths match this path search and focus.')).toBeTruthy();
 fireEvent.change(target,{target:{value:'baseline'}});expect(screen.getByText('/label')).toBeTruthy();expect(screen.getByText('/nested/secret')).toBeTruthy();expect(screen.queryByText('/nested', { selector: 'article > p' })).toBeNull();expect(screen.queryByText('(root)')).toBeNull();
 fireEvent.change(target,{target:{value:'inspected'}});expect(screen.getByText('No displayed paths match this path search and focus.')).toBeTruthy();expect((search as HTMLInputElement).value).toBe('needle');
 fireEvent.change(search,{target:{value:'Not recorded'}});expect(screen.getByText('/missing')).toBeTruthy();fireEvent.change(search,{target:{value:'null'}});expect(screen.getByText('No displayed paths match this path search and focus.')).toBeTruthy();
 fireEvent.change(target,{target:{value:'baseline'}});expect(screen.getByText('/empty')).toBeTruthy();fireEvent.click(screen.getByRole('button',{name:'Reset nested path review'}));expect((target as HTMLSelectElement).value).toBe('paths');expect((search as HTMLInputElement).value).toBe('');
});

it('keeps scope and truncation visible while grouping detailed guidance behind a disclosure',()=>{
 render(<RetainedJsonPathComparison baselinePresent baseline={Object.fromEntries(Array.from({length:250},(_,i)=>[String(i),i]))} inspectedPresent inspected={{}}/>);
 expect(screen.getByText('Saved JSON only. Missing is not null. Search and focus cover a bounded preview; original field downloads stay complete.')).toBeTruthy();
 const summary=screen.getByText('Path notation, search and preview limits');expect(summary.closest('details')?.open).toBe(false);expect(screen.getByText(/Path preview limited to 200 paths and 8 levels/).closest('details')).toBeNull();expect(screen.getByRole('searchbox')).toBeTruthy();expect(screen.getByRole('combobox',{name:'Nested recorded JSON path focus'})).toBeTruthy();
});


it('focuses typed scalar differences without treating containers or missing as scalar values',()=>{
 render(<RetainedJsonPathComparison baselinePresent baseline={{same:null,number:0,typed:false,left:1,list:[1],empty:{}}} inspectedPresent inspected={{same:null,number:1,typed:'false',right:1,list:[1],empty:[]}}/>);
 const focus=screen.getByRole('combobox',{name:'Nested recorded JSON path focus'});
 expect(screen.getByRole('option',{name:'Different scalar values (2)'})).toBeTruthy();expect(screen.getByRole('option',{name:'Same scalar values (2)'})).toBeTruthy();
 fireEvent.change(focus,{target:{value:'scalarChanged'}});expect(screen.getByText('/number')).toBeTruthy();expect(screen.getByText('/typed')).toBeTruthy();expect(screen.queryByText('/left')).toBeNull();expect(screen.queryByText('/empty', { selector: 'article > p' })).toBeNull();expect(screen.queryByText('(root)')).toBeNull();
 fireEvent.change(screen.getByRole('searchbox'),{target:{value:'same'}});expect(screen.getByText('No displayed paths match this path search and focus.')).toBeTruthy();expect(screen.getByRole('option',{name:'Different scalar values (2)'})).toBeTruthy();
 fireEvent.change(focus,{target:{value:'scalarSame'}});expect(screen.getByText('/same')).toBeTruthy();expect(screen.getByText('Baseline: null. Inspected: null.')).toBeTruthy();fireEvent.click(screen.getByRole('button',{name:'Reset nested path review'}));expect((focus as HTMLSelectElement).value).toBe('all');
});

it('counts scalar equality after a side swap and resets page for scalar focus',()=>{
 const left=Object.fromEntries(Array.from({length:45},(_,i)=>[`key${i}`,i]));const {rerender}=render(<RetainedJsonPathComparison baselinePresent baseline={left} inspectedPresent inspected={{key0:0,key44:100}}/>);
 fireEvent.click(screen.getByRole('button',{name:'Last nested path page'}));const focus=screen.getByRole('combobox',{name:'Nested recorded JSON path focus'});fireEvent.change(focus,{target:{value:'scalarChanged'}});expect(screen.getByText('Path page 1 of 1. Showing matching paths 1 through 1 of 1.')).toBeTruthy();expect(screen.getByText('/key44')).toBeTruthy();
 rerender(<RetainedJsonPathComparison baselinePresent baseline={{key0:0,key44:100}} inspectedPresent inspected={left}/>);expect(screen.getByText('/key44')).toBeTruthy();expect(screen.getByText('/key44').closest('article')?.querySelector('pre')?.textContent).toBe('Baseline: 100\nInspected: 44');expect(screen.getByRole('option',{name:'Same scalar values (1)'})).toBeTruthy();
});


it('downloads all focused preview matches across path pages, including empty results without changing review',()=>{
 const save=vi.fn();const baseline=Object.fromEntries(Array.from({length:45},(_,i)=>[`key${i}`,i]));render(<RetainedJsonPathComparison baselinePresent baseline={baseline} inspectedPresent inspected={baseline} onExport={save}/>);
 fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON path focus'}),{target:{value:'scalarSame'}});fireEvent.click(screen.getByRole('button',{name:'Last nested path page'}));fireEvent.click(screen.getByRole('button',{name:'Download nested path review JSON'}));expect(save.mock.calls[0][0]).toMatchObject({search:'',target:'paths',focus:'scalarSame',previewTotal:46,truncated:false});expect(save.mock.calls[0][0].paths).toHaveLength(45);expect(screen.getByText('Path page 3 of 3. Showing matching paths 41 through 45 of 45.')).toBeTruthy();
 fireEvent.change(screen.getByRole('searchbox'),{target:{value:'no-match'}});fireEvent.click(screen.getByRole('button',{name:'Download nested path review JSON'}));expect(save.mock.calls[1][0].paths).toEqual([]);expect(save.mock.calls[1][0].search).toBe('no-match');
});


it('passes CSV the same all-page matches and explicit format without changing JSON',()=>{
 const save=vi.fn();render(<RetainedJsonPathComparison baselinePresent baseline={{x:null}} inspectedPresent inspected={{x:false}} onExport={save}/>);fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON path focus'}),{target:{value:'scalarChanged'}});
 fireEvent.click(screen.getByRole('button',{name:'Download nested path review CSV'}));fireEvent.click(screen.getByRole('button',{name:'Download nested path review JSON'}));expect(save.mock.calls[0][1]).toBe('csv');expect(save.mock.calls[1][1]).toBe('json');expect(save.mock.calls[0][0]).toEqual(save.mock.calls[1][0]);expect(save.mock.calls[0][0].paths).toHaveLength(1);
});


it('reviews an exact escaped container branch without similarly named siblings and exports branch scope',()=>{
 const save=vi.fn();const left={'a/b':{child:null},'a/b-other':{child:1},other:{child:2}};render(<RetainedJsonPathComparison baselinePresent baseline={left} inspectedPresent inspected={left} onExport={save}/>);
 fireEvent.click(screen.getByRole('button',{name:'Review nested branch /a~1b'}));expect(screen.getByText('/a~1b/child')).toBeTruthy();expect(screen.queryByText('/a~1b-other', { selector: 'article > p' })).toBeNull();expect(screen.getByRole('option',{name:'All preview paths (2)'})).toBeTruthy();
 fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON path focus'}),{target:{value:'scalarSame'}});fireEvent.click(screen.getByRole('button',{name:'Download nested path review JSON'}));expect(save.mock.calls[0][0].branch).toBe('/a~1b');expect(save.mock.calls[0][0].paths.map((p:{pointer:string})=>p.pointer)).toEqual(['/a~1b/child']);
 fireEvent.click(screen.getByRole('button',{name:'Review all nested branches'}));expect(screen.getByRole('option',{name:'Same scalar values (3)'})).toBeTruthy();expect((screen.getByRole('combobox',{name:'Nested recorded JSON path focus'}) as HTMLSelectElement).value).toBe('scalarSame');
});

it('keeps search and focus on branch navigation, resets pages and clears branch on reset',()=>{
 const value={list:Array.from({length:45},(_,i)=>i)};render(<RetainedJsonPathComparison baselinePresent baseline={value} inspectedPresent inspected={value}/>);
 fireEvent.change(screen.getByRole('searchbox'),{target:{value:'list'}});fireEvent.click(screen.getByRole('button',{name:'Review nested branch /list'}));expect((screen.getByRole('searchbox') as HTMLInputElement).value).toBe('list');expect(screen.getByText('Path page 1 of 3. Showing matching paths 1 through 20 of 46.')).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Last nested path page'}));fireEvent.click(screen.getByRole('button',{name:'Review all nested branches'}));expect(screen.getByText('Path page 1 of 3. Showing matching paths 1 through 20 of 46.')).toBeTruthy();fireEvent.click(screen.getByRole('button',{name:'Review nested branch /list'}));fireEvent.click(screen.getByRole('button',{name:'Reset nested path review'}));expect(screen.queryByRole('region',{name:'Nested path branch scope'})).toBeNull();expect(screen.getByText('47 matching paths of 47 displayed paths.')).toBeTruthy();
});


it('navigates every previewed container despite scalar focus and search, with exact escaped parent steps',()=>{
 const value={'a/b':{'~':{leaf:null}},sibling:{leaf:1}};render(<RetainedJsonPathComparison baselinePresent baseline={value} inspectedPresent inspected={value}/>);
 const focus=screen.getByRole('combobox',{name:'Nested recorded JSON path focus'}),branch=screen.getByRole('combobox',{name:'Nested recorded JSON branch'});fireEvent.change(focus,{target:{value:'scalarSame'}});fireEvent.change(screen.getByRole('searchbox'),{target:{value:'leaf'}});
 expect(screen.queryByRole('button',{name:'Review nested branch /a~1b'})).toBeNull();expect(screen.getByRole('option',{name:'/a~1b/~0'})).toBeTruthy();fireEvent.change(branch,{target:{value:'/a~1b/~0'}});expect(screen.getByText('/a~1b/~0/leaf')).toBeTruthy();expect(screen.queryByText('/sibling/leaf')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Review parent branch'}));expect((branch as HTMLSelectElement).value).toBe('/a~1b');fireEvent.click(screen.getByRole('button',{name:'Review parent branch'}));expect((branch as HTMLSelectElement).value).toBe('');expect((focus as HTMLSelectElement).value).toBe('scalarSame');expect((screen.getByRole('searchbox') as HTMLInputElement).value).toBe('leaf');expect(screen.getByText('/sibling/leaf')).toBeTruthy();
});

it('resets only the nested page when selecting an array branch with existing search',()=>{
 const value={array:Array.from({length:45},(_,i)=>i),other:{child:0}};render(<RetainedJsonPathComparison baselinePresent baseline={value} inspectedPresent inspected={value}/>);fireEvent.change(screen.getByRole('searchbox'),{target:{value:'array'}});fireEvent.click(screen.getByRole('button',{name:'Last nested path page'}));fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON branch'}),{target:{value:'/array'}});expect(screen.getByText('Path page 1 of 3. Showing matching paths 1 through 20 of 46.')).toBeTruthy();expect((screen.getByRole('searchbox') as HTMLInputElement).value).toBe('array');
});


it('keeps an unavailable selected branch explicit when swapped traversal omits it from the bounded preview',()=>{
 const many=Object.fromEntries(Array.from({length:210},(_,i)=>[`key${i}`,i]));const {rerender}=render(<RetainedJsonPathComparison baselinePresent baseline={{selected:{x:null}}} inspectedPresent inspected={many}/>);const branch=screen.getByRole('combobox',{name:'Nested recorded JSON branch'});fireEvent.change(branch,{target:{value:'/selected'}});fireEvent.change(screen.getByRole('searchbox'),{target:{value:'x'}});
 rerender(<RetainedJsonPathComparison baselinePresent baseline={many} inspectedPresent inspected={{selected:{x:null}}}/>);expect((branch as HTMLSelectElement).value).toBe('/selected');expect(screen.getByRole('option',{name:'/selected (not a displayed container)'})).toBeTruthy();expect(screen.getByText(/Selected branch \/selected is not a displayed container/)).toBeTruthy();expect(screen.getByText(/Path preview limited to 200 paths/)).toBeTruthy();expect((screen.getByRole('searchbox') as HTMLInputElement).value).toBe('x');
 fireEvent.click(screen.getByRole('button',{name:'Review all nested branches'}));expect((branch as HTMLSelectElement).value).toBe('');expect(screen.queryByText(/Selected branch \/selected is not a displayed container/)).toBeNull();
});

it('shows a selected path that became scalar without silently changing branch scope',()=>{
 const {rerender}=render(<RetainedJsonPathComparison baselinePresent baseline={{selected:{x:null}}} inspectedPresent inspected={{selected:{x:null}}}/>);fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON branch'}),{target:{value:'/selected'}});
 rerender(<RetainedJsonPathComparison baselinePresent baseline={{selected:null}} inspectedPresent inspected={{selected:false}}/>);expect(screen.getByText('Baseline: null. Inspected: boolean.')).toBeTruthy();expect(screen.getByText(/Selected branch \/selected is not a displayed container/)).toBeTruthy();expect(screen.getByText('1 matching paths of 2 displayed paths.')).toBeTruthy();fireEvent.click(screen.getByRole('button',{name:'Reset nested path review'}));expect(screen.queryByRole('region',{name:'Nested path branch scope'})).toBeNull();
});


it('orders bounded matches by escaped pointer text across pages and exports the same complete order',()=>{
 const value={z:0,array:Array.from({length:25},(_,i)=>i),'a/b':null,'a~b':false};const original=JSON.stringify(value),save=vi.fn();render(<RetainedJsonPathComparison baselinePresent baseline={value} inspectedPresent inspected={value} onExport={save}/>);
 fireEvent.click(screen.getByRole('button',{name:'Last nested path page'}));const order=screen.getByRole('combobox',{name:'Nested recorded JSON path order'});fireEvent.change(order,{target:{value:'pointer'}});expect(screen.getByText('Path page 1 of 2. Showing matching paths 1 through 20 of 30.')).toBeTruthy();
 const pointers=()=>[...document.querySelectorAll('article > p:first-child')].map(e=>e.textContent);expect(pointers().slice(0,7)).toEqual(['(root)','/array','/array/0','/array/1','/array/10','/array/11','/array/12']);expect(screen.queryByText('/z')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Download nested path review JSON'}));const review=save.mock.calls[0][0];expect(review.order).toBe('pointer');expect(review.paths).toHaveLength(30);expect(review.paths.map((p:{pointer:string})=>p.pointer)).toEqual([...review.paths.map((p:{pointer:string})=>p.pointer)].sort());fireEvent.click(screen.getByRole('button',{name:'Download nested path review CSV'}));expect(save.mock.calls[1][0]).toEqual(review);
 fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON branch'}),{target:{value:'/array'}});fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON path focus'}),{target:{value:'scalarSame'}});fireEvent.change(screen.getByRole('searchbox'),{target:{value:'1'}});expect((order as HTMLSelectElement).value).toBe('pointer');expect(pointers().slice(0,3)).toEqual(['/array/1','/array/10','/array/11']);fireEvent.click(screen.getByRole('button',{name:'Reset nested path review'}));expect((order as HTMLSelectElement).value).toBe('retained');expect(pointers().slice(0,3)).toEqual(['(root)','/z','/array']);expect(JSON.stringify(value)).toBe(original);
});

it('sorts only the original bounded preview rather than pulling omitted paths into view',()=>{
 const value=Object.fromEntries([...Array.from({length:210},(_,i)=>[`z${i}`,i]),['a-hidden',1]]);render(<RetainedJsonPathComparison baselinePresent baseline={value} inspectedPresent inspected={value}/>);fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON path order'}),{target:{value:'pointer'}});fireEvent.change(screen.getByRole('searchbox'),{target:{value:'a-hidden'}});expect(screen.getByText('No displayed paths match this path search and focus.')).toBeTruthy();expect(screen.getByText(/Path preview limited to 200 paths/)).toBeTruthy();
});


it('combines either-side recorded types with focus, search, ordering, branch and exports while separating missing from null',()=>{
 const value={branch:{empty:null,zero:0,text:'0',flag:false,list:[],object:{},gone:1}};const other={branch:{empty:false,zero:'0',text:'0',flag:false,list:[],object:{}}};const save=vi.fn(),{rerender}=render(<RetainedJsonPathComparison baselinePresent baseline={value} inspectedPresent inspected={other} onExport={save}/>);const type=screen.getByRole('combobox',{name:'Nested recorded JSON value type'});fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON branch'}),{target:{value:'/branch'}});expect(screen.getByRole('option',{name:'missing (1)'})).toBeTruthy();expect(screen.getByRole('option',{name:'null (1)'})).toBeTruthy();fireEvent.change(type,{target:{value:'missing'}});expect(screen.getByText('/branch/gone')).toBeTruthy();expect(screen.queryByText('/branch/empty')).toBeNull();
 fireEvent.change(type,{target:{value:'null'}});expect(screen.getByText('/branch/empty')).toBeTruthy();expect(screen.queryByText('/branch/gone')).toBeNull();fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON path focus'}),{target:{value:'type'}});expect(screen.getByRole('option',{name:'missing (0)'})).toBeTruthy();expect(screen.getByRole('option',{name:'Different recorded types (2)'})).toBeTruthy();fireEvent.change(screen.getByRole('searchbox'),{target:{value:'empty'}});fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON path order'}),{target:{value:'pointer'}});fireEvent.click(screen.getByRole('button',{name:'Download nested path review JSON'}));fireEvent.click(screen.getByRole('button',{name:'Download nested path review CSV'}));expect(save.mock.calls[0][0]).toMatchObject({type:'null',branch:'/branch',focus:'type',order:'pointer',search:'empty'});expect(save.mock.calls[0][0].paths).toHaveLength(1);expect(save.mock.calls[1][0]).toEqual(save.mock.calls[0][0]);
 rerender(<RetainedJsonPathComparison baselinePresent baseline={other} inspectedPresent inspected={value} onExport={save}/>);expect(screen.getByText('/branch/empty')).toBeTruthy();fireEvent.click(screen.getByRole('button',{name:'Reset nested path review'}));expect((type as HTMLSelectElement).value).toBe('all');expect(screen.getByText('/branch/gone')).toBeTruthy();
});

it('resets the nested page for type changes and excludes omitted paths from type counts',()=>{
 const value=Object.fromEntries([...Array.from({length:210},(_,i)=>[`key${i}`,i]),['hiddenNull',null]]);render(<RetainedJsonPathComparison baselinePresent baseline={value} inspectedPresent inspected={value}/>);fireEvent.click(screen.getByRole('button',{name:'Last nested path page'}));const type=screen.getByRole('combobox',{name:'Nested recorded JSON value type'});fireEvent.change(type,{target:{value:'number'}});expect(screen.getByText('Path page 1 of 10. Showing matching paths 1 through 20 of 199.')).toBeTruthy();expect(screen.getByRole('option',{name:'null (0)'})).toBeTruthy();fireEvent.change(type,{target:{value:'null'}});expect(screen.getByText('No displayed paths match this path search and focus.')).toBeTruthy();expect(screen.getByText(/Path preview limited to 200 paths/)).toBeTruthy();
});


it('targets either baseline or inspected recorded types, preserving roles on swap and scope in exports',()=>{
 const left={branch:{left:null,right:false,gone:0}},right={branch:{left:false,right:null}},save=vi.fn();const {rerender}=render(<RetainedJsonPathComparison baselinePresent baseline={left} inspectedPresent inspected={right} onExport={save}/>);const type=screen.getByRole('combobox',{name:'Nested recorded JSON value type'}),side=screen.getByRole('combobox',{name:'Nested recorded JSON type side'});fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON branch'}),{target:{value:'/branch'}});fireEvent.change(type,{target:{value:'null'}});expect(screen.getByRole('option',{name:'null (2)'})).toBeTruthy();fireEvent.change(side,{target:{value:'baseline'}});expect(screen.getByText('/branch/left')).toBeTruthy();expect(screen.queryByText('/branch/right')).toBeNull();expect(screen.getByRole('option',{name:'null (1)'})).toBeTruthy();
 fireEvent.change(side,{target:{value:'inspected'}});expect(screen.getByText('/branch/right')).toBeTruthy();expect(screen.queryByText('/branch/left')).toBeNull();fireEvent.click(screen.getByRole('button',{name:'Download nested path review JSON'}));fireEvent.click(screen.getByRole('button',{name:'Download nested path review CSV'}));expect(save.mock.calls[0][0]).toMatchObject({type:'null',typeSide:'inspected',branch:'/branch'});expect(save.mock.calls[0][0].paths.map((p:{pointer:string})=>p.pointer)).toEqual(['/branch/right']);expect(save.mock.calls[1][0]).toEqual(save.mock.calls[0][0]);rerender(<RetainedJsonPathComparison baselinePresent baseline={right} inspectedPresent inspected={left} onExport={save}/>);expect((side as HTMLSelectElement).value).toBe('inspected');expect(screen.getByText('/branch/left')).toBeTruthy();
 fireEvent.change(type,{target:{value:'missing'}});expect(screen.getByText('No displayed paths match this path search and focus.')).toBeTruthy();fireEvent.change(side,{target:{value:'baseline'}});expect(screen.getByText('/branch/gone')).toBeTruthy();fireEvent.click(screen.getByRole('button',{name:'Reset nested path review'}));expect((side as HTMLSelectElement).value).toBe('either');expect((type as HTMLSelectElement).value).toBe('all');
});

it('resets only the path page for type-side changes and keeps search, focus, branch and order',()=>{
 const value={list:Array.from({length:45},(_,i)=>i)};render(<RetainedJsonPathComparison baselinePresent baseline={value} inspectedPresent inspected={value}/>);fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON branch'}),{target:{value:'/list'}});fireEvent.change(screen.getByRole('searchbox'),{target:{value:'list'}});fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON path focus'}),{target:{value:'scalarSame'}});fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON value type'}),{target:{value:'number'}});fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON path order'}),{target:{value:'pointer'}});fireEvent.click(screen.getByRole('button',{name:'Last nested path page'}));fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON type side'}),{target:{value:'baseline'}});expect(screen.getByText('Path page 1 of 3. Showing matching paths 1 through 20 of 45.')).toBeTruthy();expect((screen.getByRole('searchbox') as HTMLInputElement).value).toBe('list');expect((screen.getByRole('combobox',{name:'Nested recorded JSON branch'}) as HTMLSelectElement).value).toBe('/list');expect((screen.getByRole('combobox',{name:'Nested recorded JSON path order'}) as HTMLSelectElement).value).toBe('pointer');expect((screen.getByRole('combobox',{name:'Nested recorded JSON path focus'}) as HTMLSelectElement).value).toBe('scalarSame');
});


it('summarizes current preview scope independently of path pages and clears only type filters',()=>{
 const value={branch:{nullValue:null,number:1},other:{nullValue:null}};render(<RetainedJsonPathComparison baselinePresent baseline={value} inspectedPresent inspected={value}/>);const scope=screen.getByRole('region',{name:'Nested path review scope'});expect(scope.textContent).toContain('all preview branches. 6 branch paths before filters; 6 matches');expect(scope.textContent).toContain('All paths in this saved field fit within the preview.');fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON branch'}),{target:{value:'/branch'}});fireEvent.change(screen.getByRole('searchbox'),{target:{value:'number'}});fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON path focus'}),{target:{value:'scalarSame'}});fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON path order'}),{target:{value:'pointer'}});fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON value type'}),{target:{value:'null'}});fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON type side'}),{target:{value:'baseline'}});expect(scope.textContent).toContain('branch /branch. 3 branch paths before filters; 0 matches across all path pages.');expect(scope.textContent).toContain('Type: null, baseline side only. Order: JSON Pointer text.');fireEvent.click(within(scope).getByRole('button',{name:'Clear nested type filters'}));expect(scope.textContent).toContain('3 branch paths before filters; 1 matches');expect(scope.textContent).toContain('Type: any recorded type, either side.');expect(screen.getByText('/branch/number')).toBeTruthy();expect((screen.getByRole('searchbox') as HTMLInputElement).value).toBe('number');expect((screen.getByRole('combobox',{name:'Nested recorded JSON path focus'}) as HTMLSelectElement).value).toBe('scalarSame');expect((screen.getByRole('combobox',{name:'Nested recorded JSON path order'}) as HTMLSelectElement).value).toBe('pointer');expect(within(scope).queryByRole('button')).toBeNull();
});

it('warns in the scope summary that counts and downloads exclude omitted preview paths',()=>{
 const value=Object.fromEntries(Array.from({length:210},(_,i)=>[`key${i}`,i]));render(<RetainedJsonPathComparison baselinePresent baseline={value} inspectedPresent inspected={value}/>);const scope=screen.getByRole('region',{name:'Nested path review scope'});expect(scope.textContent).toContain('200 branch paths before filters; 200 matches across all path pages.');expect(scope.textContent).toContain('Preview is limited; omitted paths are not searched or counted.');fireEvent.click(screen.getByRole('button',{name:'Last nested path page'}));expect(scope.textContent).toContain('200 matches across all path pages.');
});


it('wraps long escaped branch text in the branch scope, current review and unavailable warning without changing pointers',()=>{
 const key='a/'.repeat(150),pointer='/'+key.replaceAll('/','~1');const value={[key]:{child:null}};const {rerender}=render(<RetainedJsonPathComparison baselinePresent baseline={value} inspectedPresent inspected={value}/>);fireEvent.change(screen.getByRole('combobox',{name:'Nested recorded JSON branch'}),{target:{value:pointer}});expect(screen.getByRole('region',{name:'Nested path branch scope'}).querySelector('p')?.className).toContain('break-all');const scope=screen.getByRole('region',{name:'Nested path review scope'});expect(scope.querySelector('p')?.className).toContain('break-all');expect(scope.textContent).toContain(pointer);rerender(<RetainedJsonPathComparison baselinePresent baseline={{other:0}} inspectedPresent inspected={{other:1}}/>);const warning=screen.getByText(text=>text.startsWith('Selected branch '));expect(warning.className).toContain('break-all');expect(warning.textContent).toContain(pointer);expect((screen.getByRole('combobox',{name:'Nested recorded JSON branch'}) as HTMLSelectElement).value).toBe(pointer);
});
