// Node-only regression for the generated manual controls without a browser.
// Run: node test_manual_filters.js (Python 3.10+ and Node installed).
const {execFileSync}=require('child_process');
const assert=require('assert');
const vm=require('vm');
const source=execFileSync('python3',['-c','import collection_catalog as c; print(c.MANUAL_JS)'],{cwd:__dirname,encoding:'utf8'});
function element(tag){
  return {tag,children:[],value:'',events:{},open:false,checked:false,hidden:false,
    _text:'',get textContent(){return this._text+this.children.map(x=>x.textContent).join('')},
    set textContent(v){this._text=String(v);this.children=[]},
    append(...els){this.children.push(...els)},replaceChildren(...els){this.children=els},
    addEventListener(n,fn){this.events[n]=fn},setAttribute(){},focus(){},
    contains(target){return this===target||this.children.some(x=>x.contains(target))},
    querySelector(tag){return this.children.find(x=>x.tag===tag)}
  };
}
const el={};
for(const id of ['manual-query','manual-series','manual-family','manual-year','manual-format','manual-results','manual-count','manual-page','manual-prev','manual-next','manual-clear-filters'])el[id]=element(id);
const data=Array.from({length:27725},(_,i)=>({
  publication:'SC41-'+i,
  title:i===1?'Token ring guide':'Other publication',
  year:i===0?'1990':i===1?'1992':i===2?'1995':'1999',
  description:'',
  series:i===2?'SG24':'SC41',
  series_label:i===2?'IBM Redbooks':'AS/400, iSeries and IBM i',
  product_families:i===1||i===2?['AS/400, iSeries and IBM i']:[],
  original:i%2?[{href:'original.pdf',name:'original'}]:[],
  converted:[{href:'converted.pdf',name:'converted'}]
}));
let ready;
const document={getElementById:id=>el[id],createElement:element,addEventListener:(n,fn)=>{if(n==='DOMContentLoaded')ready=fn}};
const context={window:{MANUAL_INDEX:data},document,location:{search:''},URLSearchParams};
vm.createContext(context);vm.runInContext(source,context);ready();
function findCheck(parent,value){
  if(parent.tag==='input'&&parent.type==='checkbox'&&parent.value===value)return parent;
  for(const child of parent.children){const match=findCheck(child,value);if(match)return match}
}
function select(id,value,checked=true){
 const input=findCheck(el[id],value);assert(input,id+': '+value);input.checked=checked;input.events.change();
}
function resultCount(){return Number(el['manual-count'].textContent.split(' of ')[0].replaceAll(',',''))}
assert.equal(resultCount(),27725);
assert.equal(el['manual-results'].children.length,50);
el['manual-next'].events.click();assert.equal(el['manual-page'].textContent,'Page 2 of 555');
select('manual-year','1990');select('manual-year','1992');
assert.equal(resultCount(),2);assert.equal(el['manual-year'].children[0].textContent,'2 selected');
select('manual-family','AS/400, iSeries and IBM i');assert.equal(resultCount(),1);
select('manual-year','1995');assert.equal(resultCount(),2);
select('manual-series','SC41');assert.equal(resultCount(),1);
select('manual-series','SG24');assert.equal(resultCount(),2);
select('manual-format','original-only');assert.equal(resultCount(),0);
select('manual-format','converted-only');assert.equal(resultCount(),1);
el['manual-clear-filters'].events.click();assert.equal(resultCount(),27725);
el['manual-query'].value='token ring';el['manual-query'].events.input();assert.equal(resultCount(),1);
assert.equal(el['manual-results'].children[0].children[1].children.length,2);
console.log('PASS: 27,725-record pagination, OR within filters, AND across filters, clear and title search');
