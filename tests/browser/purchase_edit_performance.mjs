
import fs from 'node:fs'
import path from 'node:path'
import os from 'node:os'
import http from 'node:http'
import {spawn} from 'node:child_process'
import {build} from 'vite'
import vue from '@vitejs/plugin-vue'
import {fileURLToPath} from 'node:url'
// Build real components against simulated API responses. No business database is accessed.
const cwd=fileURLToPath(new URL('../../',import.meta.url))
const chromePath=[process.env.CHROME_BIN,'C:/Program Files/Google/Chrome/Application/chrome.exe','C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe','/usr/bin/chromium'].find(p=>p&&fs.existsSync(p))
if(!chromePath)throw Error('Set CHROME_BIN to an installed Chromium browser')
const src=path.join(cwd,'src').replaceAll('\\','/')
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'purchase-edit-regression-'))
const out=path.join(temp,'dist')
const dataCode=`
import {reactive} from 'vue'
export const state={requests:0,ui:null}
export const route=reactive({query:{},fullPath:'/admin/purchase/inbound/applications/131/edit'})
export const router={push(){},replace(c){route.query=c.query}}
const line=(q,r)=>({orderItemId:16,productType:'raw-material',productId:9,productName:'螺丝',unit:'件',orderedQty:q,effectivePurchaseQty:q,receivedQty:r,remainingQty:q-r,warehouseId:1})
const order=(id,status,extra={})=>({id,orderNo:'CG'+id,status,orderDate:'2026-12-15',storeId:1,warehouseName:'原料仓',items:[line(1000,0)],version:2,...extra})
const orders=[order(1,'approved'),order(2,'partial'),order(3,'completed'),order(4,'approved'),order(5,'partial'),order(6,'pending',{sourceType:'inbound-application'}),order(7,'pending')]
const prior={orderNo:'CG-A',orderId:131,version:4,orderDate:'2026-12-15',storeId:1,status:'rejected',sourceType:'inbound-application',invoiceRequired:false,reviewHistory:[{reason:'请修改数量',lines:[]}],items:[{orderItemId:16,productType:'raw-material',productId:9,productName:'螺丝',warehouseId:1,warehouseName:'原料仓',orderedQty:1000,unit:'件'}]}
export const request=async c=>{
 state.requests++
 if(c.method!=='GET'){state.sent=JSON.parse(JSON.stringify(c)); return state.fail ? {success:false,message:'模拟失败'} : {success:true}}
 const url=c.url
 if(url==='/purchase-orders/131/available-inbound')return {...prior,items:[line(1000,500)]}
 if(url==='/purchase-orders')return orders
 if(url==='/purchase-orders/131')return state.mode==='regular'?{...prior,sourceType:'purchase-order',status:'draft',purchaser:'原采购人'}:prior
 if(url==='/admin/directory/document-personnel'){
  const isSale=state.mode==='sales'||state.mode==='sales-empty'
  if(c.params?.role!==(isSale?'sales':'purchase'))throw Error('Wrong personnel role')
  const employees=state.mode==='sales-empty'?[]:[{id:1,displayName:isSale?'财务成员':'采购成员'}]
  return {success:true,employees}
 }
 if(url==='/suppliers')return Array.from({length:19},(_,i)=>({id:i+1,supplierName:'供应商'+i,phone:'1861610'+i}))
 if(url==='/products')return [{id:9,storeIds:[1],name:'成品九号',code:'FINISH-9',unit:'件'}]
 if(url==='/stock-inbounds')return []
 if(url==='/stores')return [{id:1,name:'测试门店'}]
 if(url==='/warehouses')return [{id:1,name:'原料仓',storeId:1}]
 if(url==='/raw-material-products')return Array.from({length:3},(_,i)=>({id:9+i,storeIds:[1],code:'SP'+i,name:'螺丝'+i,unit:'件'}))
 if(url==='/stock-balances')return c.params?.type==='finished-product'?[{productId:9,productType:'finished-product',quantity:92,storeId:1,warehouseId:1}]:Array.from({length:9},(_,i)=>({productType:'raw-material',productId:9+i%3,storeId:1,warehouseId:1,quantity:10}))
 return []
}
request.get=(url,config)=>request({url,method:'GET',...config})
`
const entry=`
import {createApp,nextTick} from 'vue'
import {createPinia} from 'pinia'
import List from 'SOURCE_DIR/views/admin/purchase/PurchaseList.vue'
import Form from 'SOURCE_DIR/components/admin/BusinessDocumentForm.vue'
import directive from 'SOURCE_DIR/directives/tableLayout.js'
import {state,route} from 'fixture-data'
let app,observer
const wait=ms=>new Promise(r=>setTimeout(r,ms))
const frame=()=>new Promise(r=>requestAnimationFrame(r))
const stats={rebuilds:0,before:0,updated:0,directiveMs:0,rectReads:0,styleReads:0,mutations:0}
const originalRect=Element.prototype.getBoundingClientRect
Element.prototype.getBoundingClientRect=function(...a){stats.rectReads++;return originalRect.apply(this,a)}
const oldStyle=window.getComputedStyle
window.getComputedStyle=function(...a){stats.styleReads++;return oldStyle.apply(this,a)}
const wrap={}
for(const hook of ['mounted','beforeUpdate','updated','beforeUnmount']){
 wrap[hook]=(...a)=>{
  if(hook==='beforeUpdate')stats.before++
  if(hook==='updated')stats.updated++
  const t=performance.now()
  try{return directive[hook]?.(...a)}finally{stats.directiveMs+=performance.now()-t}
 }
}
async function mount(scenario,layout){
 app?.unmount()
 document.querySelector('#app').innerHTML=''
 if(scenario!=='restore')sessionStorage.clear()
 if(scenario==='restore' && state.legacy){const key='admin_business_document_drafts',d=JSON.parse(sessionStorage.getItem(key));Object.assign(d['purchase-order'].form.items[0],{showDropdown:true,filteredProducts:[{name:'old'}]});sessionStorage.setItem(key,JSON.stringify(d))}
 state.mode=scenario;state.sent=null;state.ui=null;state.fail=false
 route.query={}
 const list=['orders','reason','inbound'].includes(scenario)
 const props=list?{mode:scenario==='inbound'?'inbound':'orders'}
  :scenario==='receipt'?{documentType:'purchase',purchaseOrderId:131}
  :scenario==='independent'?{documentType:'purchase'}
  :['sales','sales-empty'].includes(scenario)?{documentType:'sale'}
  :scenario==='new-purchase'?{documentType:'purchase-order'}
  :{documentType:'purchase-order',action:'edit',documentId:131,applicationMode:scenario!=='regular'}
 app=createApp(list?List:Form,props)
 app.config.errorHandler=err=>{state.error=err.stack||String(err)}
 app.use(createPinia())
 app.directive('table-layout',layout?wrap:{})
 app.mount('#app')
 await wait(200)
 await nextTick()
 if(scenario==='reason'){
  const row=Array.from(document.querySelectorAll('.record-row')).find(r=>r.textContent.includes('CG6'))
  const detail=Array.from(row?.querySelectorAll('button')||[]).find(b=>b.title==='查看详情'||b.textContent.trim()==='查看详情')
  if(!detail)throw Error('Missing detail button')
  detail.click()
  await nextTick()
  const reject=Array.from(document.querySelectorAll('button')).find(b=>b.textContent.trim()==='退回修改')
  if(!reject)throw Error('Missing reject button')
  reject.click()
  await nextTick()
 }
 await wait(120)
 await frame()
 if(state.error)throw Error(state.error)
 if(state.ui?.loadFailed)throw Error('Form failed to load')
 return {rows:document.querySelectorAll('.record-row').length,formRows:state.ui?.form.items.length}
}
function reset(){
 for(const k of Object.keys(stats))stats[k]=0
 state.requests=0
 observer?.disconnect()
 const header=document.querySelector('table thead .table-column-resize-handle').parentElement
 observer=new MutationObserver(rs=>{
  stats.mutations+=rs.length
  for(const change of rs) if(change.target===header && [...change.addedNodes].some(node=>node.classList?.contains('table-column-resize-handle'))) stats.rebuilds++
 })
 observer.observe(document.querySelector('#app'),{subtree:true,attributes:true,childList:true,characterData:true})
}
async function type(scenario){
 reset()
 const input=scenario==='reason'?document.querySelector('textarea[aria-label="操作原因"]'):scenario==='product'?document.querySelector('input[aria-label="商品"]'):document.querySelector('input[placeholder="申请用途、交期等补充说明"]')
 if(!input)throw Error('Missing input for '+scenario)
 const values=scenario==='product'?['螺','螺丝','螺丝0','螺','螺丝','螺丝1','螺','螺丝','螺丝2','螺']:Array.from({length:10},(_,i)=>'a'.repeat(i+1))
 const durations=[]
 for(const value of values){
  const start=performance.now()
  input.value=value
  input.dispatchEvent(new Event('input',{bubbles:true}))
  await nextTick()
  durations.push(performance.now()-start)
  await frame()
 }
 await wait(180)
 await frame()
 observer.disconnect()
 return {stats:{...stats,requests:state.requests},inputMs:durations,totalInputMs:durations.reduce((a,b)=>a+b,0)}
}
window.fixture={mount,type,state,nextTick,wait,frame}
`
const virtual={
 '\0perf-entry':entry.replaceAll('SOURCE_DIR',src),
 '\0fixture-data':dataCode,
 '\0fixture-router':"export {route,router} from 'fixture-data';import {route,router} from 'fixture-data';export const useRoute=()=>route;export const useRouter=()=>router;export const onBeforeRouteLeave=()=>{};export const onBeforeRouteUpdate=()=>{};",
 '\0fixture-request':"export {request as default} from 'fixture-data'",
 '\0fixture-user':"export const useUserStore=()=>({name:'测试仓库员',hasPerm:()=>true})",
 '\0fixture-business':"import {useBusinessDocument as real} from 'SOURCE_DIR/composables/documents/useBusinessDocument.js';import {state} from 'fixture-data';export function useBusinessDocument(p){const ui=real(p);state.ui=ui;return ui}".replaceAll('SOURCE_DIR',src),
 '\0fixture-excel':"export const HEADER_STYLE={};export const DATA_STYLE={};export const exportToExcel=()=>{}",
 '\0fixture-print':"import {state} from 'fixture-data';export default props=>{state.print=props.variables;return null}",
 '\0fixture-empty':"export default ()=>null"
}
const substitutions=[
 [/\/api\/request(?:\.js)?$/,'\0fixture-request'],
 [/\/stores\/user(?:\.js)?$/,'\0fixture-user'],
 [/\/composables\/documents\/useBusinessDocument(?:\.js)?$/,'\0fixture-business'],
 [/\/utils\/excelExport(?:\.js)?$/,'\0fixture-excel'],
 [/(?:PurchaseInvoicePanel|ExportSettingsDialog|PrintTemplateSelector)\.vue$/,'\0fixture-empty']
]
await build({
 configFile:false,logLevel:'warn',define:{'process.env.NODE_ENV':JSON.stringify('production')},
 plugins:[{name:'fixture',enforce:'pre',
  resolveId(id,importer){
   if(id==='perf-entry'||id.replaceAll('\\','/').endsWith('/perf-entry'))return '\0perf-entry'
   if(id==='fixture-data')return '\0fixture-data'
   if(id.endsWith('PrintTemplateSelector.vue'))return '\0fixture-print'
   if(id==='vue-router')return '\0fixture-router'
   if(id===src+'/composables/documents/useBusinessDocument.js')return id
   const normalized=id.replaceAll('\\','/')
   if(normalized==='./request'&&importer?.replaceAll('\\','/').startsWith(src+'/api/'))return '\0fixture-request'
   for(const [re,to] of substitutions)if(re.test(normalized))return to
  },
  load(id){return virtual[id]}
 },vue()],
 resolve:{alias:{'@':path.join(cwd,'src')}},
 build:{outDir:out,emptyOutDir:false,minify:false,lib:{entry:'perf-entry',name:'PurchaseEditRegression',formats:['iife'],fileName:()=> 'fixture.js'}}
})
console.log('Purchase components built')
const files=fs.readdirSync(out)
const css=files.filter(f=>f.endsWith('.css'))
const html='<!DOCTYPE html><html><head><meta charset="UTF-8">'+css.map(f=>'<link rel="stylesheet" href="/'+f+'">').join('')+'<style>body{margin:0;font-family:Arial,sans-serif}#app{min-height:900px}</style></head><body><div id="app"></div><script src="/fixture.js"></script></body></html>'
const server=http.createServer((req,res)=>{
 if(req.url==='/'){res.setHeader('Content-Type','text/html;charset=utf-8');res.end(html);return}
 const name=path.basename(new URL(req.url,'http://local').pathname)
 const file=path.join(out,name)
 if(!fs.existsSync(file)){res.statusCode=404;res.end();return}
 res.setHeader('Content-Type',name.endsWith('.css')?'text/css':'application/javascript')
 res.end(fs.readFileSync(file))
})
await new Promise(r=>server.listen(0,'127.0.0.1',r))
const port=server.address().port
const chrome=spawn(chromePath,['--headless=new','--remote-debugging-port=0','--remote-debugging-address=127.0.0.1','--user-data-dir='+path.join(temp,'chrome-profile'),'--no-first-run','--no-default-browser-check','--disable-background-networking','--disable-extensions','--window-size=1440,900','about:blank'],{windowsHide:true,stdio:['ignore','ignore','pipe']})
const closed=new Promise((resolve,reject)=>{chrome.once('error',reject);chrome.once('close',resolve)})
let stderr=''
chrome.stderr.on('data',d=>stderr+=d.toString())
let socket
const watchdog=setTimeout(()=>{console.error('Timeout',stderr);chrome.kill();process.exit(2)},60000)
try {
 const active=path.join(temp,'chrome-profile','DevToolsActivePort')
 for(let i=0;i<150&&!fs.existsSync(active);i++)await new Promise(r=>setTimeout(r,100))
 if(!fs.existsSync(active))throw Error('Chrome debugger unavailable '+stderr.slice(-1500))
 console.log('Isolated Chrome started')
 const debugPort=Number(fs.readFileSync(active,'utf8').split('\n')[0])
 const tabs=await fetch('http://127.0.0.1:'+debugPort+'/json/list').then(r=>r.json())
 console.log('Connected to debugger')
 const page=tabs.find(t=>t.type==='page')
 socket=new WebSocket(page.webSocketDebuggerUrl)
 await new Promise((resolve,reject)=>{socket.addEventListener('open',resolve,{once:true});socket.addEventListener('error',reject,{once:true})})
 let seq=0
 const pending=new Map()
 const browserErrors=[]
 socket.addEventListener('message',e=>{
  const m=JSON.parse(e.data)
  if(m.id){const p=pending.get(m.id);pending.delete(m.id);if(m.error)p.reject(Error(JSON.stringify(m.error)));else p.resolve(m.result)}
  if(m.method==='Runtime.exceptionThrown')browserErrors.push(m.params.exceptionDetails.exception?.description||m.params.exceptionDetails.text)
 })
 const call=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;const timeout=setTimeout(()=>{pending.delete(id);reject(Error('CDP timeout '+method+' '+stderr.slice(-1000)))},15000);pending.set(id,{resolve:r=>{clearTimeout(timeout);resolve(r)},reject:e=>{clearTimeout(timeout);reject(e)}});socket.send(JSON.stringify({id,method,params}))})
 const evaluate=async expression=>{
  const r=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true})
  if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text)
  return r.result.value
 }
 await call('Runtime.enable')
 await call('Page.enable');await call('Emulation.setFocusEmulationEnabled',{enabled:true})
 await call('Performance.enable')
 await call('Page.navigate',{url:'http://127.0.0.1:'+port+'/'})
 for(let i=0;i<100;i++){
  if(await evaluate('!!window.fixture'))break
  await new Promise(r=>setTimeout(r,100))
 }
 if(!await evaluate('!!window.fixture'))throw Error('Missing fixture '+browserErrors.join('\n'))
 const pageHelpers=String.raw`
const {mount,state,nextTick,frame,wait}=fixture
const $=sel=>document.querySelector(sel), all=sel=>Array.from(document.querySelectorAll(sel))
const assert=(ok,msg)=>{if(!ok)throw Error(msg)}
const type=async (el,str)=>{assert(el,'missing input '+str);el.value=str;el.dispatchEvent(new Event('input',{bubbles:true})); await nextTick()}
const click=async (el)=>{assert(el,'missing button');el.click();await nextTick()}
const button=label=>all('button').find(b=>b.textContent.trim()===label)
const draft=()=>JSON.parse(sessionStorage.getItem('admin_business_document_drafts') || '{}')['purchase-order']
const table=()=>$('.products-table')
const aligned=label=>{
 const count=table().tHead.rows[0].cells.length
 assert(table().querySelectorAll('col').length===count,'colgroup misaligned '+label)
 for(const tr of table().rows)assert(Array.from(tr.cells).reduce((s,x)=>s+x.colSpan,0)===count,label+' misaligned '+tr.outerHTML.slice(0,290))
}
`
 const checks=[
  async function verifyDialog(){
    await mount('reason',true)
    const reason=()=>$('.custom-modal textarea'), select=()=>$('.custom-modal select')
    const confirm=()=>$('.custom-modal .btn-modal-confirm')
    const adjust=()=>$('.records-table [role=separator]')
    const handle=adjust()
    await type(reason(),'   ')
    assert(confirm().disabled,'empty allowed')
    select().selectedIndex=1;select().dispatchEvent(new Event('change',{bubbles:true}));await nextTick()
    await type(reason(),' 修改数量 ')
    assert(!confirm().disabled&&select().selectedIndex===1,'selection lost on type')
    await click($('.custom-modal .btn-modal-cancel'));await wait(360)
    await click(button('退回修改'));await wait(100)
    assert(reason().value===''&&select().selectedIndex===0&&confirm().disabled,'stale dialog')
    select().selectedIndex=1;select().dispatchEvent(new Event('change',{bubbles:true}));await nextTick()
    await type(reason(),' 修改数量 ')
    assert(adjust()===handle,'list reconstructed')
    state.fail=true
    await click(confirm());await wait(70)
    assert($('.workflow-warning')?.textContent.includes('模拟失败')&&reason().value.trim()==='修改数量'&&select().selectedIndex===1,'lost fields on failure '+JSON.stringify(state.sent))
    state.fail=false
    await click(confirm());await wait(400)
    assert(state.sent?.url==='/purchase-orders/6/reject'&&state.sent.data.itemId===16&&state.sent.data.reason==='修改数量'&&!reason(),'wrong reject request '+JSON.stringify(state.sent))
    await mount('orders',true)
    const keyword=$('.compact-keyword input'), start=adjust()
    await type(keyword,'cg')
    assert(start===adjust()&&all('.record-row').length===7,'same matches reset')
    await type(keyword,'CG6')
    assert(all('.record-row').length===1&&$('.record-row').textContent.includes('CG6'),'filter wrong')
    await type(keyword,'zzzz')
    assert(all('.record-row').length===0,'filter empty')
    await type(keyword,'螺丝')
    assert(all('.record-row').length===7,'filter by name')
    await type(keyword,'')
    return 'dialog, select line, failure, retry, list keyword OK'
  },
  async function verifyForm(){
    localStorage.clear()
    const key='business-document-purchase-order-application'
    localStorage.setItem('table-column-order:'+key,JSON.stringify(['申请数量','序号']))
    localStorage.setItem('table-column-hidden:'+key,JSON.stringify(['型号编码']))
    await mount('remark',true)
    const first=()=>table().tHead.rows[0].cells[0]
    const rows=()=>all('.products-table tbody tr:not(.total-row)')
    const qty=()=>$('.products-table input[aria-label="申请数量"]')
    const product=()=>$('.products-table input[aria-label="商品"]')
    const stock=()=>$('.purchase-stock-cell')?.textContent.trim()
    assert(rows().length===8,'8 lines')
    assert(first().textContent.includes('申请数量')&&!table().tHead.textContent.includes('型号编码'),'setting '+table().tHead.textContent)
    assert(rows()[0].cells[0].contains(qty()),'first cell')
    assert(stock().startsWith('30'),'stock '+stock())
    aligned('setup')
    const handle=first().querySelector('[role=separator]'), col=table().querySelector('col')
    const start=col.style.width
    handle.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true,cancelable:true}));await frame()
    const width=col.style.width
    assert(start!==width,'width unchanged '+width)
    qty().focus()
    await type(qty(),'500')
    assert($('.total-row').textContent.includes('500')&&state.ui.totalQuantity===500,'total wrong '+$('.total-row').textContent)
    assert(qty()===document.activeElement,'focus lost')
    await type($('.products-table input[aria-label="行备注"]'),'即时修改')
    assert(handle.isConnected && width===col.style.width,'column size lost')
    await wait(500)
    assert(draft().form.items[0].remark==='即时修改','line draft')
    await click($('button[aria-label="在下方插入一行"]'))
    assert(rows().length===9,'add row failed')
    aligned('added')
    assert(rows()[0].cells[0].contains(qty())&&qty().value==='500','add moved qty')
    await click(rows()[1].querySelector('button[aria-label="删除此行"]'))
    assert(rows().length===8,'delete failed')
    aligned('removed')
    assert(rows()[0].cells[0].contains(qty())&&qty().value==='500','delete moved qty')
    product().focus();await nextTick();await frame()
    assert($('.product-dropdown')?.style.top,'dropdown unpositioned')
    product().dispatchEvent(new CompositionEvent('compositionstart',{bubbles:true}));await type(product(),'zhong')
    assert(state.ui.form.items[0].productId==='9','IME cleared chosen line')
    product().value='fin';product().dispatchEvent(new CompositionEvent('compositionend',{bubbles:true}));await nextTick()
    assert(all('button.product-option').length===1&&$('button.product-option').textContent.includes('成品九号'),'filter mismatch '+$('.product-dropdown')?.textContent)
    await click($('button.product-option'))
    assert(stock().startsWith('92')&&product().value==='成品九号','finished stock '+stock())
    assert(!$('.product-dropdown'),'dropdown still open')
    product().blur();product().focus();await nextTick()
    await type(product(),'SP1')
    assert($('button.product-option')?.textContent.includes('螺丝1'),'code filter')
    await click($('button.product-option'));await type(qty(),'501')
    assert(stock().startsWith('30'),'raw stock')
    await type($('input[placeholder="申请用途、交期等补充说明"]'),'页面关闭前修改')
    window.dispatchEvent(new Event('pagehide'))
    const saved=draft().form
    assert(saved.items[0].quantity===501&&saved.remark==='页面关闭前修改','draft not flushed')
    assert(!('filteredProducts' in saved.items[0])&&!('showDropdown' in saved.items[0]),'stored dropdown')
    await mount('restore',true)
    assert(qty()?.value==='501'&&state.ui.form.remark==='页面关闭前修改','restore lost')
    await click($('.business-document-form button[type="submit"]'));await wait(180)
    assert(state.sent?.url==='/purchase-inbound-applications/131'&&state.sent.method==='PUT'&&state.sent.data.status==='pending'&&!('invoiceRequired' in state.sent.data)&&state.sent.data.items[0].orderedQty===501,'resubmit '+JSON.stringify(state.sent)+' '+$('.validation-hint')?.textContent)
    assert(!draft(),'discard failed')
    return 'saved order and hidden columns, resize, add/remove, quantity, stock, composition, selection, idle draft, pagehide, restore, resubmit OK'
  },
  async function verifyRegular(){
    localStorage.clear()
    await mount('regular',true)
    const ui=state.ui
    assert(!ui.readOnly,'readonly')
    const toggle=async value=>{ui.form.invoiceRequired=value;await nextTick();await frame();aligned('invoice '+value)}
    await toggle(false)
    const count=table().tHead.rows[0].cells.length
    await toggle(true)
    assert(table().tHead.rows[0].cells.length===count+3&&$('.products-table [aria-label="含税单价"]'),'invoice input missing')
    await toggle(false);await toggle(true)
    const input=$('input[aria-label="采购供应商"]')
    input.focus();await nextTick();await frame()
    assert($('.customer-dropdown')?.style.top&&all('.customer-option').length===15,'supplier dropdown')
    await click($('[aria-label="下一页供应商"]'))
    assert(all('.customer-option').length===4,'pagination')
    await type(input,'186161017')
    assert(all('.customer-option').length===1&&$('.customer-option').textContent.includes('供应商17'),'supplier filter')
    await click($('.customer-option'))
    assert(input.value==='供应商17'&&!$('.customer-dropdown'),'supplier selection '+input.value)
    const purchaser=$('.purchaser-field select')
    assert(purchaser?.value==='原采购人' && purchaser.selectedOptions[0].textContent.includes('历史记录') && [...purchaser.options].some(option=>option.value==='采购成员'),'recorded purchaser or current candidates lost')
    return 'tax columns, supplier search, paging, selection and recorded purchaser OK'
  },
  async function verifyNewPurchasePersonnel(){
    localStorage.clear()
    await mount('new-purchase',true)
    const purchaser=$('.purchaser-field select')
    assert(purchaser?.value==='' && [...purchaser.options].map(option=>option.value).join(',')===',采购成员','purchase candidates '+purchaser?.outerHTML)
    return 'new purchase offers only the configured candidates'
  },
  async function verifyTabs(){
    localStorage.clear()
    await mount('inbound',true)
    const check=label=>{const t=$('.records-table');assert(t.tHead.rows[0].cells.length===t.querySelectorAll('col').length,label+' colgroup');for(const tr of t.rows)assert(Array.from(tr.cells).reduce((s,x)=>s+x.colSpan,0)===t.tHead.rows[0].cells.length,label+' misaligned '+tr.textContent)}
    const mode=async label=>{await click(all('.purchase-flow-switch button').find(b=>b.textContent.includes(label)));await wait(150);check(label)}
    check('inbound')
    await mode('采购申请')
    assert($('.records-table thead').textContent.includes('申请单号'),'application heading missing')
    await mode('实收入库')
    assert($('.records-table thead').textContent.includes('入库 / 采购单号'),'receipt heading missing')
    return 'inbound and application tab switch and colgroups OK'
  },
  async function verifyDraft(){
    localStorage.clear()
    await mount('remark',true)
    assert(state.print===undefined,'unexpected invisible preview')
    state.ui.form.items[0].quantity=612
    state.ui.openPrint();await nextTick()
    assert(state.print?.items?.[0].quantity===612,'preview missing or stale')
    state.ui.closePrintTemplateDialog();await nextTick()
    state.legacy=true;await mount('restore',true);state.legacy=false
    assert(!('filteredProducts' in state.ui.form.items[0]) && state.ui.form.items[0].quantity===612,'old restore incorrect')
    const a=$('input[aria-label="商品"]')
    a.focus();await nextTick();a.blur();a.focus()
    await wait(250);assert($('.product-dropdown'),'reopen lost focus')
    a.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));await nextTick()
    assert(!$('.product-dropdown'),'escape')
    return 'print on demand, legacy drafts and rapid focus switch OK'
  },
  async function verifyOther(){
    localStorage.clear()
    await mount('independent',true)
    const ui=state.ui
    ui.form.storeId='1';ui.onStoreChange();await nextTick()
    const row=ui.form.items[0]
    row.productType=ui.inboundType;row.productId='9';ui.onProductChange(row);await nextTick()
    assert(row.goodsName&&table().textContent.includes(row.goodsName)&&!$('.products-table input[aria-label="剩余待收"]'),'independent data')
    await type($('.products-table input[aria-label="实收数量"]'),'80')
    assert($('.total-row').textContent.includes('80'),'independent total')
    aligned('independent')
    await mount('receipt',true)
    aligned('receipt')
    assert($('.products-table input[aria-label="剩余待收"]').value==='500','remaining')
    await type($('.products-table input[aria-label="实收数量"]'),'100')
    assert($('.receipt-delta')?.textContent.includes('400'),'receipt delta '+$('.receipt-delta')?.textContent)
    await click($('.fill-remaining'));assert($('.products-table input[aria-label="实收数量"]').value==='500','fill remaining')
    return 'independent inbound, purchase receipts and totals OK'
  },
  async function verifySale(){
    localStorage.clear()
    await mount('sales',true)
    const ui=state.ui
    const salesperson=$('.salesperson-field select')
    assert(salesperson && [...salesperson.options].map(option=>option.value).join(',')===',财务成员','sales candidates')
    const count=ui.form.items.length
    const input=$('input[aria-label="行备注"]')
    await type(input,'销售备注')
    assert(ui.form.items[0].remark==='销售备注','sale remark')
    await click($('button[aria-label="在下方插入一行"]'))
    assert(ui.form.items.length===count+1,'sales add')
    await click(all('button[aria-label="删除此行"]')[1])
    assert(ui.form.items.length===count,'sales remove')
    aligned('sale')
    await mount('sales-empty',true)
    const emptySelect=$('.salesperson-field select')
    assert(emptySelect?.options.length===1 && emptySelect.options[0].textContent==='暂无可选业务员','empty department')
    return 'sale remark, add/remove, totals alignment, filtered and empty personnel options OK'
  }
 ]
 for(const check of checks){
  const result=await evaluate('(async()=>{'+pageHelpers+'\nreturn await ('+check.toString()+')()\n})()')
  console.log(check.name+': '+result)
 }
 for(const scenario of ['reason','remark','product']){
  await evaluate('localStorage.clear(); fixture.mount('+JSON.stringify(scenario)+',true)')
  const result=await evaluate('fixture.type('+JSON.stringify(scenario)+')')
  if(result.stats.rebuilds!==0 || result.stats.styleReads!==0 || result.stats.requests!==0){
    throw Error('Unnecessary table rebuild, style read or API request while typing '+scenario+': '+JSON.stringify(result))
  }
  console.log(JSON.stringify({scenario,...result.stats,totalInputMs:result.totalInputMs}))
 }
 console.log('Purchase edit regression checks passed')
 console.log(JSON.stringify({browserErrors,temp}));if(browserErrors.length)throw Error('browser errors')
 await call('Browser.close').catch(()=>{})
} finally {
 clearTimeout(watchdog)
 socket?.close()
 if(chrome.exitCode===null)chrome.kill()
 server.closeAllConnections()
 await new Promise(r=>server.close(r))
 await closed
 const resolved=fs.realpathSync(temp)
 const tempRoot=fs.realpathSync(os.tmpdir())+path.sep
 if(!resolved.toLowerCase().startsWith(tempRoot.toLowerCase()))throw Error('Refusing cleanup outside temp directory')
 fs.rmSync(resolved,{recursive:true,force:true,maxRetries:5,retryDelay:200})
}

