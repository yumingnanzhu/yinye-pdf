// Offline component tests: evaluate the real rendering functions against an in-memory DOM adapter.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict')
const js=fs.readFileSync(path.join(__dirname,'..','web','app.js'),'utf8')
new vm.Script(js)
const elements={},handlers={},calls=[],id='0000000000000000'
function element(selector){
    return elements[selector]??={innerHTML:'',textContent:'',content:'local-nonce',classList:{toggle(){}},
       disabled:false,checked:false,focus(){},value:'',closest(){return null},querySelector:element,
       querySelectorAll(){return []},addEventListener(){},checkValidity(){return !this.invalid}}
}
const doc={id,name:'Sample <book>.pdf',source:true,original:true,available:false,pages:7,size:3000000,state:'ready',created:1798522135}
const plan={model:'Hy-MT3-30B-A3B-Q4_K_M',size:36,token:'123',preview:'456',completed:5,
  pending:Array.from({length:31},(_,i)=>({page:i<20?1:2,row:{id:i+6,role:'body',src:'Section '+i+' <img src=x>',context:i%2?'':"Before & after"}}))}
const fetch=async(p,opts)=>{
    assert.match(p,/^\/api\//);calls.push([p,opts])
    const val=p.endsWith('colab-preview')?plan:p.endsWith('library')?{docs:[doc],active:null}:p.endsWith('environment')?{
        modelSize:1024,engine:true,editorSize:8192,report:true,ocr:true,tiny:true,fonts:true,colab:true}:doc
    return {ok:true,json:async()=>val}
}
const document={body:element('body'),querySelector:element,querySelectorAll:()=>[],addEventListener:(name,f)=>handlers[name]=f}
const location={hash:'#home'},window={addEventListener(){},scrollTo(){}}
const ctx=vm.createContext({console,window,document,location,fetch,Blob,setTimeout,clearTimeout,setInterval(){},innerWidth:1366,doc,plan})
const run=src=>vm.runInContext(src,ctx)
const rendered=(s='#main')=>element(s).innerHTML
run(js.slice(0,js.indexOf('load().catch(e=>')))
async function tests(){
    await run('load()')
    assert.equal(run('initialProvider({colab:true,engine:false,modelSize:0})'),'colab')
    assert.equal(run('initialProvider({colab:true,engine:true,modelSize:1})'),'offline')
    assert.equal(run('initialProvider({colab:false,engine:false})'),'offline')
    assert.match(rendered(),/本机离线/)
    assert.match(rendered(),/Colab 云端/)
    assert.match(rendered(),/核验报告/)
    assert.match(rendered(),/id="enhance"/)
    assert.match(rendered(),/Sample &lt;book&gt;/)
    assert.equal(calls.filter(x=>x[1].method==='POST').length,0)
    run("state.provider='colab';state.view='task';state.id=doc.id;renderTask(doc)")
    assert.match(rendered(),/识别并预览待发文字/)
    assert.doesNotMatch(rendered(),/id="enhance"/)
    await assert.rejects(run("run(doc,'start')"),/请先核对/)
    assert.equal(calls.filter(x=>x[1].method==='POST').length,0)
    doc.cachedMode='small'
    run("renderTask(doc)")
    assert.match(rendered(),/不会启动本机识别或翻译模型/)
    assert.match(rendered(),/用已有识别结果预览待发文字/)
    run("state.mode='tiny';renderTask(doc)")
    assert.doesNotMatch(rendered(),/只读缓存/)
    run("state.mode='small'")
    doc.state='preview';doc.provider='colab'
    element('#cloud-limit').valueAsNumber=1
    await run('renderCloudPreview(doc)')
    assert.match(rendered(),/确认发送并开始翻译/)
    assert.match(rendered(),/待发文字/)
    assert.match(rendered(),/全部 31 段/)
    assert.match(element('#cloud-fit').textContent,/含准备时间/)
    assert.equal(run('estimateCloudMinutes([])'),null)
    const estimate=run("estimateCloudMinutes(Array.from({length:2952},()=>({row:{src:'x'.repeat(192),context:'x'.repeat(233)}})))")
    assert(estimate.low>110&&estimate.low<150&&estimate.high>190&&estimate.high<260)
    const beforeFilter=element('#cloud-fit').textContent
    assert.match(rendered('#cloud-list'),/&lt;img src=x&gt;/)
    assert.doesNotMatch(rendered('#cloud-list'),/<img src=x>/)
    assert.equal(element('[data-do=confirm-cloud]').disabled,true)
    await run("run(doc,'confirm-colab')")
    assert.equal(calls.filter(x=>x[1].method==='POST').length,0)
    run('state.plan.part=2;showCloudText()')
    assert.match(rendered('#cloud-list'),/Section 20/)
    element('#cloud-page').value='2'
    element('#cloud-search').value='Section 30'
    run('showCloudText(true)')
    assert.equal(run('state.plan.filtered.length'),1)
    assert.equal(run('state.plan.pending.length'),31)
    run('updateCloudCost()')
    assert.equal(element('#cloud-fit').textContent,beforeFilter)
    assert.match(rendered('#cloud-pages'),/1 段/)
    element('#cloud-ok').checked=true
    element('#cloud-limit').invalid=true
    run('updateCloudCost()')
    assert(element('[data-do=confirm-cloud]').disabled)
    element('#cloud-limit').invalid=false
    run('updateCloudCost()')
    assert(!element('[data-do=confirm-cloud]').disabled)
    await run("run(doc,'confirm-colab')")
    const posts=calls.filter(x=>x[1].method==='POST')
    assert.equal(posts.length,1)
    assert.equal(posts[0][1].headers['X-Yinye'],'local-nonce')
    let sent=JSON.parse(posts[0][1].body)
    assert.equal(sent.action,'confirm-colab');assert(sent.confirmed)
    assert.equal(sent.units,1)
    assert.equal(sent.preview,plan.preview)
    assert(!('pending' in sent));assert(!('src' in sent))
    doc.state='paused';doc.percent=34
    run('renderTask(doc)');assert.match(rendered(),/重新预览待发文字/)
    doc.state='running';doc.operation='confirm';doc.phase='正在云端翻译';doc.units=1;doc.rate=1.32
    run('renderTask(doc)');assert.match(rendered(),/1.32 单元/)
    doc.state='done';doc.available=true;doc.characters=120;doc.blocks=16;doc.cost={count:0}
    const gap=run("flagButton({gaps:[{b:[1,2,10,12]}]},-1,'疑似漏识图片署名',doc)")
    assert.match(gap,/定位补排/);assert.match(gap,/data-do="gap"/)
    assert.doesNotMatch(gap,/#-1|disabled/)
    assert.match(run("flagButton({},0,'没有文字',doc)"),/disabled/)
    assert.match(run("flagButton({},7,'请核对',doc)"),/data-do="locate"/)
    const hint=run("compareNames({id:3,variants:[{src:'Lee <img>',form:'李',block:2}]},[{id:2,src:'<script>',zh:'李某 <svg>'}])")
    assert.match(hint,/对照第 2 框/)
    assert.match(hint,/data-do="locate" data-block="2"/)
    assert.match(hint,/&lt;script&gt;/)
    assert.doesNotMatch(hint,/<script>|<img>|<svg>/)
    assert.equal(run("compareNames({id:1,variants:[{block:2}]},[{id:2,retain:true}])"),'')
    assert.equal(run("compareNames({id:1},[])"),'')
    const newspaper=run("compareNames({id:7,variants:[{src:'The Times',form:'纽约时报',block:1,kind:'publication'}]},[{id:1,src:'THE NEW YORK TIMES',zh:'纽约时报 国际'}])")
    assert.match(newspaper,/本页页眉写的是“纽约时报”/)
    assert.match(newspaper,/data-do="locate" data-block="1"/)
    assert.match(newspaper,/指本报还是另一家媒体/)
    run('renderTask(doc)');assert.match(rendered(),/无需|未申请显卡/)
    assert.match(rendered(),/更换翻译方式/)
    doc.state='preview';plan.pending=[];plan.completed=36
    await run('renderCloudPreview(doc)')
    assert.match(rendered(),/使用已有译文排版/)
    assert.doesNotMatch(rendered(),/确认发送并开始翻译/)
    doc.state='ready'
    await run("run(doc,'prepare-colab')")
    const cached=JSON.parse(calls.filter(x=>x[1].method==='POST').at(-1)[1].body)
    assert.equal(cached.cachedOnly,true);assert.equal(cached.action,'prepare-colab')
    const find=run("findHTML(doc,{total:22,pages:2,part:0,parts:2,dirty:true,matches:[{id:2,page:4,role:'body',src:['<svg>','EXAMPLE','&'],zh:['测试','结果','<img>']}]})")
    assert.match(find,/共 22 处，分布在 2 页，含已存草稿/)
    assert.match(find,/&lt;svg&gt;<mark>EXAMPLE<\/mark>&amp;/)
    assert.doesNotMatch(find,/<img>|<svg>/)
    assert.match(find,/data-do="find-show"/);assert.match(find,/data-do="find-next"/)
    assert.match(run("findHTML(doc,{total:0,parts:0,matches:[]})"),/没有找到/)
    run("state.book={drawer:'find',page:1};doc.state='done';doc.available=true;doc.modified=false")
    ctx.lookupCalls=[]
    const savedFetch=ctx.fetch
    let done
    ctx.fetch=async (url,opts)=>{
        assert.ok(url.endsWith('/find'));assert.equal(opts.method,'POST')
        assert.equal(opts.headers['X-Yinye'],'local-nonce')
        ctx.lookupCalls.push(JSON.parse(opts.body))
        const r=ctx.lookupCalls.length
        if(r===1)await new Promise(resolve=>done=resolve)
        return {ok:true,json:async()=>({total:1,part:0,parts:1,pages:1,matches:[{page:r,id:3,role:'body',src:['','EN',''],zh:['','检索'+r,'']}]})}
    }
    element('#book-scope').value='zh';element('#book-query').value='前一项'
    run('lookup()');await new Promise(r=>setTimeout(r,12))
    element('#book-query').value='新词'
    run('lookup()');await new Promise(r=>setTimeout(r,12))
    assert.ok(done);done();await new Promise(r=>setTimeout(r,12))
    assert.match(rendered('#find-list'),/检索2/);assert.doesNotMatch(rendered('#find-list'),/检索1/)
    assert.deepEqual(ctx.lookupCalls[1],{q:'新词',scope:'zh',part:0})
    assert.deepEqual(Array.from(run('state.book.hits.map(x=>x.page)')),[2])
    ctx.fetch=savedFetch
    // Swap the left comparison without rebuilding an open editor or sending text.
    const beforeSwitch=calls.length
    run("state.id=doc.id;state.book={page:6,audit:[],drawer:'edit',touched:true,dirtyPages:new Set(),mode:'pair',zoom:2,rev:2}")
    const left=()=>run("paperHTML(doc,state.book,'source')")
    assert.doesNotMatch(left(),/reference-edition/)
    doc.comparisons={automatic:'0123456789abcdef',generic:'ab01ab01ab01ab01'}
    assert.match(left(),/混元自动稿/);assert.match(left(),/通用流程稿/)
    const pane=element('.pane[data-kind=source]'),image=element('img'),zone=element('.paperzone')
    pane.dataset={kind:'source'};image.dataset={w:'2420'};image.style={}
    image.naturalWidth=2420;image.naturalHeight=3850
    zone.setAttribute=(key,value)=>zone[key]=value;zone.scrollTop=777
    run("switchReference('generic')")
    assert.match(image.src,/page\/6\?kind=generic&width=2420.*version=ab01ab01ab01ab01$/)
    assert.match(rendered('.edition-link'),/compare\/generic\?version=ab01ab01ab01ab01#page=6/)
    assert.match(left(),/value="generic" selected/)
    assert.match(run("paperHTML(doc,state.book,'zh')"),/kind=zh/)
    assert.equal(zone.scrollTop,777);assert.equal(run('state.book.touched'),true)
    run("switchReference('other')");assert.equal(pane.dataset.version,'generic')
    run("switchReference('automatic')");assert.match(image.src,/kind=automatic.*version=0123456789abcdef$/)
    run("state.book.mode='source'");assert.doesNotMatch(left(),/kind=automatic|reference-edition/)
    run("state.book.mode='pair';switchReference('source')");assert.match(image.src,/kind=source/)
    assert.equal(rendered('.edition-link'),'');assert.equal(calls.length,beforeSwitch)
    delete doc.comparisons
    // The two articles on B5 share the same folio but land on different lines.
    // Feed the real exported audit to the UI without displaying a browser.
    const bookPath=path.join(__dirname,'..','data','eb3b2c202f9fc5cc','audit.json')
    if(fs.existsSync(bookPath)){
        const audit=JSON.parse(fs.readFileSync(bookPath,'utf8'))
        if(audit[24]?.reading_links){
            ctx.audit=audit;doc.state='done';doc.available=true;doc.modified=false;doc.pages=audit.length
            run("state.id=doc.id;state.book={page:25,audit,drawer:'',dirtyPages:new Set(),mode:'pair',zoom:1,rev:1}")
            const buttons=()=>run("paperLinks(doc,state.book)")
            assert.equal((buttons().match(/data-do="reading"/g)||[]).length,4)
            const two=audit[24].reading_links.filter(l=>l.target===29)
            assert.equal(two.length,2);assert.notEqual(two[0].target_tag,two[1].target_tag)
            run("globalThis.testLanding=[];changePage=async(n,k)=>{testLanding.push([n,k]);state.book.page=n}")
            const click=l=>run("action({dataset:{do:'reading',tag:"+l.tag+"},closest:()=>null})")
            for(const l of two){
                await click(l)
                assert.deepEqual(Array.from(ctx.testLanding.at(-1)),[29,l.target_tag])
                const back=audit[28].reading_links.find(z=>z.tag===l.target_tag)
                await click(back)
                assert.deepEqual(Array.from(ctx.testLanding.at(-1)),[25,l.tag])
            }
            run("state.book.drawer='edit'");assert.match(buttons(),/ hidden/)
            await click(two[0]);assert.equal(ctx.testLanding.length,4)
            run("state.book.drawer=''")
            doc.modified=true;assert.equal(buttons(),'');doc.modified=false
            const tag=audit[24].reading_links[0]
            tag.excerpt='<img src=x onerror=bad()>'
            assert.doesNotMatch(buttons(),/<img/)
            tag.target=54;assert.equal((buttons().match(/data-do="reading"/g)||[]).length,3)
            run("state.book=null")
        }
    }
    console.log('OK · offline defaults, text-only preview, escaping, search, budget, consent, interruption, cached path')
}
tests().catch(e=>{console.error(e.message.slice(0,400),e.stack.split('\n').filter(s=>/at /.test(s)).slice(-5));process.exitCode=1})
