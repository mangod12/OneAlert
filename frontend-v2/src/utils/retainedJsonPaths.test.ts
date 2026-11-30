import { describe, expect, it } from 'vitest';
import { retainedJsonPaths, retainedJsonPathReview } from './retainedJsonPaths';
describe('retained JSON paths',()=>{
 it('preserves typed presence, null, array indices and escaped keys',()=>{
  const result=retainedJsonPaths(true,{'a/b':{'~':null},list:[false,0],empty:{}},true,{'a/b':{},list:['false'],empty:[]});
  expect(result.truncated).toBe(false);expect(result.paths.map(item=>item.pointer)).toEqual(['','/a~1b','/a~1b/~0','/list','/list/0','/list/1','/empty']);
  expect(result.paths[2]).toMatchObject({baselinePresent:true,baseline:null,baselineType:'null',inspectedPresent:false,inspectedType:'missing'});
  expect(result.paths[4]).toMatchObject({baseline:false,baselineType:'boolean',inspected:'false',inspectedType:'string'});expect(result.paths[6]).toMatchObject({baselineType:'object',inspectedType:'array'});
 });
 it('distinguishes absent roots and scalar roots while descending the present container',()=>{
  expect(retainedJsonPaths(false,undefined,true,null).paths[0]).toMatchObject({baselineType:'missing',inspectedType:'null'});
  expect(retainedJsonPaths(true,0,true,{key:false}).paths[1]).toMatchObject({pointer:'/key',baselinePresent:false,inspected:false});
 });
 it('handles own special keys without inheriting prototype properties',()=>{
  const left=JSON.parse('{"__proto__":{"constructor":0}}');const result=retainedJsonPaths(true,left,true,{});expect(result.paths[2]).toMatchObject({pointer:'/__proto__/constructor',baseline:0,inspectedPresent:false});
 });
 it('bounds wide and deep previews without changing original values',()=>{
  const wide=Object.fromEntries(Array.from({length:250},(_,i)=>[String(i),i]));const result=retainedJsonPaths(true,wide,false,undefined);expect(result.paths.length).toBe(200);expect(result.truncated).toBe(true);expect(Object.keys(wide).length).toBe(250);
  let deep:unknown=null;for(let i=0;i<12;i++)deep={child:deep};const d=retainedJsonPaths(true,deep,true,deep);expect(d.paths.length).toBe(9);expect(d.truncated).toBe(true);
 });
 it('does not mark exact bounds truncated unless paths are omitted',()=>{
  expect(retainedJsonPaths(true,Object.fromEntries(Array.from({length:199},(_,i)=>[String(i),null])),false,undefined).truncated).toBe(false);
 });
});


it('exports only selected paths with typed presence and no container child blobs',()=>{
 const result=retainedJsonPaths(true,{'a/b':null,secret:{hidden:'private'},array:[false]},true,{});
 const review=retainedJsonPathReview({search:'',target:'paths',focus:'all',paths:result.paths.filter(item=>['','/a~1b','/array'].includes(item.pointer)),previewTotal:result.paths.length,truncated:true});
 expect(review.matching_path_count).toBe(3);expect(review.preview_truncated).toBe(true);expect(review.paths[0]).toEqual({pointer:'',baseline:{present:true,type:'object',container_size:3},inspected:{present:true,type:'object',container_size:0},container_size_change:{kind:'object',baseline_size:3,inspected_size:0,difference:-3}});expect(review.paths[1]).toEqual({pointer:'/a~1b',baseline:{present:true,type:'null',scalar:null},inspected:{present:false,type:'missing'}});expect(JSON.stringify(review)).not.toContain('private');expect(JSON.stringify(review)).not.toContain('hidden');
});

it('exports full saved same-kind container size change without hidden children and omits it otherwise',()=>{
 const result=retainedJsonPaths(true,{a:[1,2],b:{x:1},c:[],s:1},true,{a:[1],b:[],c:[],s:2});
 const review=retainedJsonPathReview({search:'',target:'paths',focus:'all',paths:result.paths.filter(item=>['/a','/b','/s'].includes(item.pointer)),previewTotal:result.paths.length,truncated:false});
 const byPointer=Object.fromEntries(review.paths.map(item=>[item.pointer,item]));
 expect(byPointer['/a'].container_size_change).toEqual({kind:'array',baseline_size:2,inspected_size:1,difference:-1});
 expect('container_size_change' in byPointer['/b']).toBe(false);
 expect('container_size_change' in byPointer['/s']).toBe(false);
 expect(JSON.stringify(review)).not.toContain('"x"');
});
