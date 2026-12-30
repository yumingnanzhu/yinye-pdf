"use strict";
const $ = (selector, from=document) => from.querySelector(selector);
const $$ = (selector, from=document) => [...from.querySelectorAll(selector)];
const main = $('#main'), dialog = $('#dialog'), input = $('#input'), notice = $('#notice');
const token = $('meta[name=yinye]').content;
const esc = x => String(x ?? '').replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt = x => Number(x || 0).toLocaleString('zh-CN');
const bytes = n => n > 1e9 ? (n/1024**3).toFixed(2)+' GB' : n>1024**2 ? (n/1024**2).toFixed(1)+' MB' : Math.ceil(n/1024)+' KB';
const when = seconds => new Intl.DateTimeFormat('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}).format(seconds*1000);
const duration = s => s>=3600?Math.floor(s/3600)+' 小时 '+Math.floor(s/60)%60+' 分钟':s>=60?Math.floor(s/60)+' 分 '+Math.floor(s)%60+' 秒':Math.max(0,Math.floor(s))+' 秒';
const paths = {
 cloud:'<path d="M6 18h12a4 4 0 0 0 .2-8A6.6 6.6 0 0 0 5.4 9 4.6 4.6 0 0 0 6 18Z"/><path d="m9 12 3-3 3 3m-3-3v6"/>',
 settings:'<circle cx="12" cy="12" r="3"/><path d="m9 5 1-3h4l1 3 2 1 3-.5 2 3.5-2 2v2l2 2-2 3.5-3-.5-2 1-1 3h-4l-1-3-2-1-3 .5-2-3.5 2-2v-2L2 9l2-3.5L7 6Z"/>',
 power:'<path d="M12 2v10m-6-7a9 9 0 1 0 12 0"/>',
 arrow:'<path d="M4 12h16m-6-6 6 6-6 6"/>', back:'<path d="M20 12H4m6-6-6 6 6 6"/>',
 next:'<path d="m9 6 6 6-6 6"/>', prev:'<path d="m15 6-6 6 6 6"/>',
 folder:'<path d="M3 18V6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v1M3 19h16l3-9H6Z"/>',
 upload:'<path d="M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4M12 16V3m-5 5 5-5 5 5"/>',
 check:'<path d="m5 12 4 4L19 6"/>',
 shield:'<path d="m12 2 8 3v6c0 6-4.5 9-8 11-3.5-2-8-5-8-11V5z"/><path d="m8 12 3 3 5-6"/>',
 pic:'<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="m3 17 5-5 4 4 4-5 5 5"/>',
 tune:'<path d="M3 7h5m4 0h9M3 17h9m4 0h5"/><circle cx="10" cy="7" r="2"/><circle cx="14" cy="17" r="2"/>',
 close:'<path d="m6 6 12 12M18 6 6 18"/>', plus:'<path d="M12 4v16M4 12h16"/>',
 minus:'<path d="M4 12h16"/>', search:'<circle cx="10.5" cy="10.5" r="7.5"/><path d="m16 16 5 5"/>',
 play:'<path d="M6 4v16l13-8z"/>',pause:'<path d="M8 5v14m8-14v14" stroke-width="3"/>',
 book:'<path d="M12 6C9 4 6 4 2 4v14c4 0 7 0 10 2 3-2 6-2 10-2V4c-4 0-7 0-10 2Zm0 0v14"/>',
 edit:'<path d="m15 5 4 4M4 20l4-1 13-13-4-4L4 15Z"/><path d="M12 20h9"/>',
 down:'<path d="M3 16v3a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-3M12 3v13m-5-5 5 5 5-5"/>',
 export:'<path d="M14 4h6v6m0-6-9 9M11 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-6"/>',
 panels:'<rect x="2.8" y="4" width="18.4" height="16" rx="2"/><path d="M9 4v16M5.5 8h1M5.5 12h1M5.5 16h1"/>',
 fit:'<path d="M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6"/><rect x="9" y="7" width="6" height="10" rx=".7"/>',
 width:'<path d="M3 5v14m18-14v14M6 12h12M9 9l-3 3 3 3m6-6 3 3-3 3"/>',
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
 bolt:'<path d="m14 2-10 12h7l-1 8 10-13h-7z"/>',
 focus:'<path d="M8 3H4a1 1 0 0 0-1 1v4m13-5h4a1 1 0 0 1 1 1v4M3 16v4a1 1 0 0 0 1 1h4m13-5v4a1 1 0 0 1-1 1h-4M6 12h12M8 8h8M8 16h6"/>',
 flag:'<path d="M5 21V4c6-4 8 4 15 0v10c-7 4-9-4-15 0"/>',
 save:'<path d="M5 3h12l4 4v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Zm2 18v-8h10v8M8 3v5h8V3"/>',
 sync:'<path d="M20 10a8 8 0 0 0-14-4L3 9m0-5v5h5m-4 5a8 8 0 0 0 14 4l3-3m0 5v-5h-5"/>',
 box:'<rect x="3" y="3" width="18" height="18" rx="2" stroke-dasharray="3 3"/><path d="M8 8h8m-4 0v8m-2 0h4"/>',
 info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10v.5"/>',
};
const ic = name => name ? `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${paths[name]||''}</svg>` : '';
const btn = (action,icon,label,style='',extra='') => `<button class="btn ${style}" data-do="${action}" ${extra}>${ic(icon)}${label}</button>`;
const icon = (action,symbol,label,extra='') => `<button class="icon" data-do="${action}" title="${label}" aria-label="${label}" ${extra}>${ic(symbol)}</button>`;
const link = (action,symbol,label) => `<button class="link" data-do="${action}">${ic(symbol)}${label}</button>`;
$$('[data-icon]').forEach(el=>el.innerHTML=ic(el.dataset.icon));
const state={docs:[],active:null,view:'home',id:null,mode:'small',enhance:true,env:null,busy:false,stopped:false,paused:null,filter:'all',query:'',book:null,provider:'offline',plan:null,config:null};
let routeSerial=0, toastTimer;
const docById = uid=>state.docs.find(r=>r.id===uid);
const current = ()=>docById(state.id);
const endpoint = (id,action)=>'/api/'+id+'/'+action;
const comparisonNames={automatic:'混元自动稿',generic:'通用流程稿'};
const sideAvailable=(d,k)=>Object.hasOwn(comparisonNames,k)&&/^[a-f0-9]{16}$/.test(d.comparisons?.[k]||'');
const imgurl = (d,page,kind='source',width=170,v=0) => endpoint(d.id,`page/${page}?kind=${kind}&width=${width}&edition=${kind=='zh'?d.edition:0}&v=${v}`+
    (sideAvailable(d,kind)?'&version='+d.comparisons[kind]:''));
const ready = d=>d.available && d.state==='done';
const busy = d=>d.state==='running';
function toast(text,error=false){
    clearTimeout(toastTimer);notice.textContent=text;notice.className='on'+(error?' err':'');
    toastTimer=setTimeout(()=>{notice.className=''},error?5900:3100);
}
function fail(error){
    const message=error instanceof TypeError?'无法连接到本机服务。请重新启动印页，再刷新页面。':error.message||String(error);
    if(dialog.open){
        let box=$('.errorbox',dialog);
        if(!box){box=document.createElement('div');box.className='errorbox';$('.modalbody',dialog).append(box)}
        box.textContent=message;
    }else toast(message,true);
}
async function api(path,data){
    let options={cache:'no-store'};
    if(data!==undefined){
        const file=data instanceof Blob;
        options={...options,method:'POST',headers:{'X-Yinye':token,'Content-Type':file?'application/pdf':'application/json'},body:file?data:JSON.stringify(data)};
    }
    const result=await fetch(path,options);
    const body=await result.json().catch(()=>({error:'本机服务返回异常，请刷新页面'}));
    if(!result.ok||body.error && !body.id)throw new Error(body.error||'无法完成此操作');
    return body;
}
function modal(title,body,footer=''){
    dialog.innerHTML=`<div class="modaltop"><h2 id="m-title">${title}</h2>${icon('close','close','关闭窗口')}</div><div class="modalbody">${body}${footer?'<div class="buttonrow">'+footer+'</div>':''}</div>`;
    dialog.setAttribute('aria-labelledby','m-title');if(!dialog.open)dialog.showModal();
}
function ask(title,message,confirmText,style='primary'){
    return new Promise(resolve=>{
        modal(title,'<p>'+esc(message)+'</p>',btn('close','','取消')+btn('confirm','',confirmText,style));
        dialog.returnValue='';
        dialog.addEventListener('close',()=>resolve(dialog.returnValue==='ok'),{once:true});
    })
}
async function fetchLibrary(){
    const response=await api('/api/library');state.docs=response.docs;state.active=response.active;
    if(state.active!==state.paused)state.paused=null;
    const live=docById(state.active),cloud=live?.provider==='colab'&&live.operation==='confirm'&&!live.released;
    const tag=$('.local');
    tag.classList.toggle('has-cloud',cloud);
    tag.innerHTML='<i></i>'+(cloud?'Colab 任务中':'本机离线');
    tag.title=cloud?'正在处理已确认的云端任务':'查看离线环境与 Colab 支持';
}
function status(d){
    const [cls,text]=d.state==='done' && d.modified?['draft','待导出']:d.state==='done' && !d.available?['paused','成品已移走']:
       [d.state,({done:'已完成',ready:'待翻译',preview:'待确认',running:'处理中 '+Math.floor(d.percent)+'%',paused:'已暂停',error:'需处理'})[d.state]||'待翻译'];
    return `<span class="status ${cls}">${text}</span>`;
}
function meta(d,date=false){
    return `<div class="meta"><span>${d.pages} 页</span><span>${bytes(d.size)}</span>${date?'<span>'+when(d.updated||d.created)+'</span>':''}</div>`;
}
function pdfLink(d,label='打开 PDF'){
    return `<a target="_blank" rel="noopener" class="btn small" href="${endpoint(d.id,'pdf')}?v=${d.edition}">${ic('export')}${label}</a>`;
}
function record(d){
    const action=ready(d)?'read':'task';
    return `<div class="rec" data-id="${d.id}"><button class="opendoc" data-do="${action}" title="${esc(d.name)}">
      <span class="thumb">${d.original||d.available?'<img loading="lazy" src="'+imgurl(d,1,d.original?'source':'zh',112)+'" alt="">':ic('book')}</span>
      <span class="min0"><span class="title ellipsis">${esc(d.name)}</span>${meta(d,true)}</span></button>
      ${status(d)}<div class="buttonrow">
      ${ready(d)?(d.modified?btn('export','save','导出修订','small'):pdfLink(d))+btn('read','book','对照校阅','small primary')+icon('task','tune','查看详情与翻译设置'):
        btn('task',busy(d)?'clock':d.state==='ready'?'arrow':'play',busy(d)?'查看进度':d.state==='ready'?'准备翻译':d.state==='preview'?'核对待发文字':d.state==='error'?'查看原因':'继续处理','small primary')}
    </div></div>`;
}
function recent(){
    return state.docs.length?`<section class="section"><div class="section-head"><h2>最近文档</h2><button data-do="library" class="link">全部文档 ${ic('next')}</button></div>
     <div class="panel">${state.docs.slice(0,3).map(record).join('')}</div></section>`:'';
}

const art=`<svg class="paperart" viewBox="0 0 218 138" fill="none" aria-hidden="true">
  <path d="M14 117H206" stroke="#cfdfd6" stroke-linecap="round"/>
  <path d="M29 94C2 48 51 12 104 12s113 17 91 77c-20 47-143 45-166 5" fill="#e3eee7"/>
  <g transform="rotate(-11 74 73)">
   <rect x="39" y="25" width="79" height="99" rx="5" fill="#ccded4"/>
   <rect x="37" y="22" width="79" height="99" rx="5" fill="#fff" stroke="#8dac9e"/>
   <path d="M47 35h59M47 64h59" stroke="#c3d4ca"/>
   <text x="48" y="58" font-family="Georgia,serif" font-weight="bold" font-size="22" fill="#486c5c">Aa</text>
   <path d="M48 74h21m-21 6h21m-21 6h21m-21 6h17m-17 9h21m-21 6h16M77 93h28m-28 7h28m-28 7h21" stroke="#a4b9af" stroke-width="2" stroke-linecap="round"/>
   <path d="M76 73h29v15H76z" fill="#bfdbcc"/>
  </g>
  <g transform="rotate(8 142 75)">
   <rect x="100" y="15" width="83" height="109" rx="5" fill="#89a699" opacity=".3"/>
   <rect x="98" y="12" width="83" height="109" rx="5" fill="#fffefa" stroke="#649282" stroke-width="1.3"/>
   <path d="M107 24h65m-65 31h65" stroke="#a6c9b7"/>
   <text x="107" y="49" font-family="SimSun,serif" font-weight="bold" font-size="22" fill="#13594f">中文</text>
   <rect x="108" y="63" width="29" height="22" fill="#c9e4d6" rx="1.5"/>
   <path d="m108 80 10-10 6 7 5-5 8 8v5h-29" fill="#468572"/>
   <circle cx="131" cy="68" r="2.6" fill="#dd9457"/>
   <path d="M144 64h26m-26 6h26m-26 6h26m-26 6h17m-53 10h28m-28 6h28m-28 6h28m-28 6h21m15-18h26m-26 6h26m-26 6h26m-26 6h18" stroke="#99b7aa" stroke-linecap="round" stroke-width="2.1"/>
  </g>
  <circle cx="96" cy="76" r="16" fill="#13594f" stroke="#f7faf7" stroke-width="3"/>
  <path d="M89 76h14m-6-6 6 6-6 6" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M18 46h10m-5-5v10M190 93h12m-6-6v12" stroke="#d8965d" stroke-width="2" stroke-linecap="round"/>
  <circle cx="60" cy="12" r="3" fill="#98c2ad"/><circle cx="198" cy="48" r="3" fill="#aacbbb"/>
</svg>`;
const cachedCloud = d=>state.provider==='colab'&&!!d&&d.cachedMode===state.mode;
const settings = () => `<aside class="panel side settings-wrap"><h2>${ic('tune')}翻译设置</h2>
  <div class="langrow"><div><small>原文语言</small><strong>英语</strong></div>${ic('arrow')}<div><small>译文语言</small><strong>简体中文</strong></div></div>
  <div class="provider"><div class="formlabel">翻译方式</div><div class="choice" aria-label="翻译方式">
    ${[['offline','shield','本机离线'],['colab','cloud','Colab 云端']].map(([k,i,t])=>`<button data-do="provider" data-mode="${k}" class="${k===state.provider?'chosen':''}" aria-pressed="${state.provider===k}">${ic(i)}${t}</button>`).join('')}
  </div><p class="providerhint">${state.provider==='colab'?'混元 30B。确认待发文字与计算预算后才联网。':'断网可用。翻译在这台电脑上完成，会占用本机显卡或处理器。'}</p></div>
  <div><div class="formlabel">扫描件识别</div><div class="choice" aria-label="扫描件识别">
    ${[['small','focus','精细识别'],['tiny','bolt','快速识别']].map(([k,i,t])=>`<button data-do="mode" data-mode="${k}" class="${k===state.mode?'chosen':''}" aria-pressed="${state.mode===k}" ${k==='tiny'&&state.env&&!state.env.tiny?'disabled':''}>${ic(i)}${t}</button>`).join('')}
  </div><p class="modehint">${modeText()}</p></div>
  ${state.provider==='colab'?`<p class="cloudhint">${ic('info')}<span>${state.view==='task'&&cachedCloud(current())?'全书已有识别结果。只读缓存，不会启动本机识别或翻译模型。':'新页面先在本机识别。翻译只在 Colab 运行，按使用时长扣计算单元。'}</span></p>`:`<label class="enhance"><span><b>本机二次校译</b><small>${state.env?.editorSize?'复核标题、长句和疑点，耗时会增加。':'本机缺少校译模型，当前仅使用主模型。'}</small></span>
  <input type="checkbox" role="switch" aria-label="本机二次校译" id="enhance" ${state.enhance?'checked':''} ${!state.env?.editorSize?'disabled':''}></label>`}
  <div class="policy">${ic('pic')}<span>保留照片、插图和图内文字。整页扫描的文章与图外说明会参与翻译。</span></div>
</aside>`;
function modeText(){return state.mode==='small'?'适合报纸、杂志和小字多栏版面。识别后会复查疑似漏行。':'适合字迹清晰、结构简单的页面。跳过漏行复查，翻译模型不变。'}
function renderHome(){
    main.innerHTML=`<div class="wrap"><div class="intro"><div><h1>翻译 PDF</h1><p>将英文报刊和文档译成中文，保留原来的分栏、字号层次和图片位置。</p></div></div>
      <div class="grid"><div class="panel dropframe"><div class="drop" data-do="pick" role="button" aria-label="选择或拖入一个 PDF 文件" tabindex="0">
        ${art}<h2>拖入 PDF 文件</h2><p>支持扫描件、文字版和混合页面，单份最大 2 GB</p>
        <span class="btn primary large">${ic('folder')}选择 PDF 文件</span>
      </div></div>${settings()}</div>
      <div id="recent">${recent()}</div>
      <div class="fineprint">${ic('shield')}PDF 和图片始终留在本机，只有确认使用 Colab 时才会发送待译文字。${state.env?.report?link('report','book','查看样报核验报告'):''}</div></div>`;
}
function renderLibrary(){
    main.innerHTML=`<div class="wrap"><div class="intro"><div><h1>文档库</h1><p>继续翻译、对照原文或打开已导出的中文版。</p></div>${btn('pick','plus','导入 PDF','primary')}</div>
    <div class="searchbar"><label class="search">${ic('search')}<input type="search" id="query" placeholder="搜索文件名" aria-label="搜索文件名" value="${esc(state.query)}"></label>
    <select id="filter" aria-label="按状态筛选">${[['all','全部状态'],['todo','未完成'],['running','处理中'],['done','已完成'],['draft','待导出']].map(([v,t])=>`<option value="${v}" ${state.filter===v?'selected':''}>${t}</option>`).join('')}</select><span id="count" class="count"></span></div>
    <div class="panel" id="results"></div></div>`;
    filterLibrary();
}
function filterLibrary(){
    const list=state.docs.filter(d=>d.name.toLowerCase().includes(state.query.trim().toLowerCase()) &&
        (state.filter==='all'||(state.filter==='draft'?d.modified:state.filter==='todo'?!ready(d):d.state===state.filter)));
    $('#count').textContent='共 '+list.length+' 份';
    $('#results').innerHTML=list.map(record).join('') || `<div class="empty">${ic('book')}<h3>${state.docs.length?'没有匹配的文档':'还没有导入文档'}</h3>
    <p class="subtle">${state.docs.length?'请换个文件名或筛选条件':'从工作台选择一份英文 PDF 即可开始'}</p>${state.docs.length?link('unfilter','sync','清除筛选'):''}</div>`;
}
function sample(d){
    return `<div class="filepreview">${d.original?`<button class="sample" data-do="source" title="预览原件"><img src="${imgurl(d,1,'source',770)}" alt="原件第 1 页"><span class="zoomtip">${ic('search')}预览原件</span></button>`:'<div class="errorbox">找不到原件，请重新导入同一份 PDF。</div>'}<span class="previewtag">原件 · 1 / ${d.pages}</span></div>`;
}
function renderTask(d){
    if(!d)return go('library');
    if(d.state==='preview'){renderCloudPreview(d).catch(fail);return}
    const fresh=d.state==='ready'||state.config===d.id;
    main.innerHTML=`<div class="wrap">
      <div class="backtitle">${icon('library','back','返回文档库')}<h1>${fresh?'准备翻译':ready(d)?'翻译完成':d.state==='error'?'处理未完成':'任务进度'}</h1></div>
      <div class="grid">${fresh?sample(d):processHTML(d)}
      <div class="panel taskpanel"><div class="between">${status(d)}${fresh?link('pick','sync','更换文件'):''}</div>
        <div class="title wrapany">${esc(d.name)}</div>${meta(d,true)}
        ${fresh?settings():`<div class="langrow"><div><small>原文语言</small><strong>英语</strong></div>${ic('arrow')}<div><small>译文语言</small><strong>简体中文</strong></div></div>
        <div class="kv"><span>扫描件识别</span><strong>${d.mode==='tiny'?'快速识别':'精细识别'}</strong></div><div class="kv"><span>翻译方式</span><strong>${d.provider==='colab'?'Colab · 混元 30B':d.enhance?'本机离线 · 二次校译':'本机离线'}</strong></div><div class="kv"><span>输出文件</span><strong>${esc(d.out)}</strong></div>
        ${d.state==='done'&&d.previous?`<div class="callout">上一次导出时文件被占用，已另存修订版。</div>`:''}
        <div class="policy">${ic('shield')}<span>工作进度保存在本机。暂时关掉浏览器标签页，后台仍会继续处理。</span></div>`}
        <div class="bottom">
        ${!d.original?btn('pick','folder','重新导入原件','primary wide'):fresh?startButton(d)+(state.config?btn('cancel-config','','取消','wide cancel-config'):''):btn('source','book','预览英文原件','wide')+(!busy(d)?btn('config','tune','更换翻译方式','wide cancel-config'):'')}
        </div>
      </div></div></div>`;
}
async function renderCloudPreview(d){
    const serial=routeSerial;
    main.innerHTML=`<div class="wrap"><div class="panel empty"><i class="spinner"></i><p>正在读取本机文字清单…</p></div></div>`;
    const plan=await api(endpoint(d.id,'colab-preview'));
    if(state.view!=='task'||state.id!==d.id||serial!==routeSerial)return;
    state.plan={...plan,id:d.id,part:0,filtered:plan.pending};
    const count=plan.pending.length;
    const textCount=plan.pending.reduce((n,x)=>n+x.row.src.length+x.row.context.length,0);
    const terms=plan.pending.filter(x=>x.row.context).length;
    main.innerHTML=`<div class="wrap cloudwrap">
      <div class="backtitle">${icon('library','back','返回文档库')}<h1>${count?'核对待发文字':'云端译文已齐'}</h1>
        <span class="status preview">${count?'等待确认':'无需再次发送'}</span></div>
      <div class="grid cloudgrid"><section class="panel clouddoc">
        <div class="between"><div class="min0"><h2 class="wrapany">${esc(d.name)}</h2><p class="subtle">${d.pages} 页　·　已收到 ${fmt(plan.completed)} / ${fmt(plan.size)} 段</p></div>${btn('source','book','核对原件','small')}</div>
        ${count?`<div class="cloudfilter"><label class="search">${ic('search')}<input id="cloud-search" type="search" placeholder="搜索原文或邻文" aria-label="搜索待发文字"></label>
          <select id="cloud-page" aria-label="按页筛选待发文字"><option value="">全部页</option>${[...new Set(plan.pending.map(x=>x.page))].sort((a,b)=>a-b).map(n=>`<option value="${n}">第 ${n} 页</option>`).join('')}</select></div>
          <p class="subtle">筛选只改变预览。发送时包含清单中的全部 ${fmt(count)} 段。</p>
          <div id="cloud-list"></div>
          <div class="between cloudpager" id="cloud-pages"></div>`:`<div class="empty">${ic('check')}<h2>本机已有所需译文</h2><p>直接按原版排版并核验 PDF，不会再启动翻译模型。</p></div>`}
      </section>
      <aside class="panel taskpanel cloudaside"><h2>${ic('cloud')} Colab 云端翻译</h2>
        <div class="kv"><span>模型</span><strong>混元 Hy-MT3 30B · Q4</strong></div>
        <div class="kv"><span>本次发送</span><strong>${fmt(count)} 段 · ${fmt(textCount)} 字符</strong></div>
        ${plan.reused?`<p class="subtle">已从上次清单复用 ${fmt(plan.reused)} 段。原文、类型、邻文和模型设置均相同，这些段落无需再次发送。</p>`:''}
        <div class="kv"><span>携带上下文</span><strong>${fmt(terms)} 段</strong></div>
        ${plan.lease?'<div class="errorbox">上一次释放未获确认。继续前请检查 Colab 运行时是否仍在扣费。</div>':''}
        ${count?`<div class="cloudlimit"><label for="cloud-limit">本轮计算预算上限</label><div class="unitbox"><input type="number" id="cloud-limit" value="1" min="0.5" max="15" step="0.1"><span>计算单元</span></div></div>
        <p class="subtle" id="cloud-time" aria-live="polite"></p>
        <p class="subtle" id="cloud-fit" aria-live="polite"></p>
        <div class="cloudhint">${ic('info')}<span>仅申请一台 T4。准备模型也会计费，余额显示可能延迟。程序会预留释放时间，单轮最长 4 小时。到限保留进度，不自动续费。实际扣费以 Colab 为准。</span></div>
        <p class="policy">${ic('shield')}<span>只发送编号、文字类型、原文及列出的上下文。PDF、图片、坐标和文件名留在本机。含敏感信息时请选本机离线。</span></p>
        <label class="consent"><input id="cloud-ok" type="checkbox"><span>我同意发送清单中的全部文字，并使用我的 Colab 计算单元。</span></label>`:''}
        <div class="bottom">${btn('confirm-cloud',count?'cloud':'save',count?'确认发送并开始翻译':'使用已有译文排版','primary large wide',count?'disabled':'')}
        ${btn('restore','back',d.canRestore?'取消并返回上一版':'返回翻译设置','wide cancel-config')}</div>
      </aside></div></div>`;
    if(count){showCloudText();updateCloudCost()}
}
function estimateCloudMinutes(rows){
    if(!rows.length)return null;
    // A rough scale for this 30B GGUF on the measured T4, including a
    // fresh start. Only unsubmitted text counts, never the search results.
    let body=0,context=0;
    for(const {row} of rows){body+=row.src.length;context+=(row.context||'').length}
    const work=162*(.26*rows.length/2952+.60*body/565227+.14*context/688191);
    return {low:Math.ceil(6+work*.75),high:Math.ceil(16+work*1.35)};
}
function updateCloudCost(){
    const field=$('#cloud-limit');if(!field)return;
    const amount=field.valueAsNumber,valid=field.checkValidity()&&Number.isFinite(amount);
    const mins=valid?amount*60/1.32:0;
    const allowed=Math.min(240,Math.floor(mins-Math.max(3,Math.min(7,mins*.10))));
    $('#cloud-time').textContent=valid?'按测试费率 1.32 单元/小时，本轮可用约 '+allowed+' 分钟。':'请填写 0.5 至 15 之间的数，最多一位小数。';
    const fit=$('#cloud-fit'), range=estimateCloudMinutes(state.plan?.pending||[]);
    if(fit){
        let note='';
        if(range&&valid){
            note='按样报速度粗估，待发内容约需 '+range.low+'–'+range.high+' 分钟，含准备时间。';
            if(range.low>240)note+='预计需要分轮完成，每轮都需重新确认。';
            else if(allowed<range.low)note+='本轮可能只能完成一部分，未完成的段落可续译。';
            else if(allowed<range.high)note+='处理较慢时可能需要续译。';
        }
        fit.textContent=note;
        fit.classList.toggle('cloud-short',!!(range&&valid&&allowed<range.low));
    }
    $('[data-do=confirm-cloud]').disabled=!valid||!$('#cloud-ok').checked;
}
function showCloudText(filter=false){
    const p=state.plan;if(!p||!$('#cloud-list'))return;
    if(filter){
        const page=Number($('#cloud-page').value),q=$('#cloud-search').value.trim().toLowerCase();
        p.filtered=p.pending.filter(x=>(!page||x.page===page)&&(!q||(x.row.src+'\n'+x.row.context).toLowerCase().includes(q)));
        p.part=0;
    }
    const size=10,n=p.filtered.length,max=Math.max(1,Math.ceil(n/size));
    p.part=Math.max(0,Math.min(p.part,max-1));
    const labels={...roles,dialogue:'对话',market:'行情标识'};
    $('#cloud-list').innerHTML=p.filtered.slice(p.part*size,(p.part+1)*size).map(({page,row})=>`<article class="cloudtext">
        <span class="meta">第 ${page} 页　·　${esc(labels[row.role]||'文段')}　·　#${row.id}</span><p lang="en">${esc(row.src)}</p>
        ${row.context?`<details><summary>会同时发送的上下文</summary><div>${esc(row.context)}</div></details>`:''}</article>`).join('')||'<div class="empty">没有匹配的文字</div>';
    $('#cloud-pages').innerHTML=btn('cloud-prev','prev','上一组','small',p.part?'':'disabled')+`<span class="meta">${fmt(n)} 段　·　${p.part+1} / ${max}</span>`+btn('cloud-next','next','下一组','small',p.part+1<max?'':'disabled');
}
function startButton(d){
    if(state.active&&state.active!==d.id)return `<div class="callout">当前有另一份文档正在处理，完成或暂停后即可开始。</div>${btn('active','clock','查看当前任务','wide')}`;
    const e=state.env;
    if(state.provider==='colab'){
        if(e&&!(e.colab&&(e.ocr||cachedCloud(d))&&e.fonts))return `<div class="errorbox">请检查 Colab CLI、识别组件和中文字体。不会自动切换到本机翻译。</div>${btn('env','settings','检查环境','wide')}`;
        if(cachedCloud(d))return btn('prepare-colab','book','用已有识别结果预览待发文字','primary large wide');
        return btn('prepare-colab','focus','识别并预览待发文字','primary large wide');
    }
    if(e && !(e.engine&&e.modelSize&&e.ocr&&e.fonts))return `<div class="errorbox">本机组件不完整，请检查离线环境。</div>${btn('env','settings','检查本机环境','wide')}`;
    return btn('start','play','开始本机翻译','primary large wide');
}
function processHTML(d){
    const stage=d.percent>=98?2:d.percent>=88||d.only_export?1:0;
    const resume=d.state==='error'||d.state==='paused'||!d.available&&d.state==='done';
    const pausing=state.paused===d.id;
    return `<div class="panel process" id="process">
        <div class="between"><h2>${d.only_export?'导出修订版':ready(d)?'中文版已就绪':'整份文档翻译'}</h2>${status(d)}</div>
        <div class="progresshead"><div><h2>${pausing?'正在保存进度':esc(d.phase)}</h2>
          <p class="subtle" style="margin-top:5px">${d.page?'第 '+d.page+' 页，共 '+d.pages+' 页':'共 '+d.pages+' 页'}${busy(d)&&d.segments?' · '+(d.provider==='colab'?'全书 ':'本页 ')+fmt(d.completed)+' / '+fmt(d.segments)+' 段':''}</p></div>
          <span class="percentage">${Math.floor(d.percent)}%</span></div>
        <div role="progressbar" aria-label="文档处理进度" aria-valuenow="${Math.floor(d.percent)}" class="track"><i style="width:${d.percent}%"></i></div>
        <div class="between"><small>${d.elapsed?'本次用时 '+duration(d.elapsed):'进度自动保留'}</small><small>${busy(d)?'后台处理中':''}</small></div>
        <div class="stages">${[d.enhance?'翻译与校译':'识别与翻译','中文排版','导出核验'].map((t,i)=>`<div class="stage ${ready(d)||stage>i?'finished':i===stage?'now':''}"><i>${ready(d)||stage>i?ic('check'):i+1}</i>${t}</div>`).join('')}</div>
        ${d.error?'<div class="errorbox">'+esc(d.error)+'</div>':''}
        ${d.provider==='colab'&&d.units?`<div class="cloudhint">${ic('cloud')}<span>${d.rate?'本次约 '+Number(d.estimate||0).toFixed(2)+' / '+d.units+' 单元，费率 '+d.rate+' 单元/小时。':'等待确认显卡状态。'} 暂停后将请求释放本次实例。</span></div>`:''}
        ${ready(d)&&d.provider==='colab'&&d.cost?`<div class="callout">${d.cost.count?'本轮处理 '+fmt(d.cost.count)+' 段，按运行时间估算约 '+Number(d.cost.estimate||0).toFixed(2)+' 个计算单元，实际扣费以 Colab 为准。':'已使用本机保存的 Colab 译文，本次未申请显卡。'}</div>`:''}
        ${busy(d)?`<div class="callout">${pausing?'当前识别或翻译片段结束后将暂停，请稍候。':'处理时请保持电脑唤醒。长篇报刊会花较多时间，可随时暂停，下次从已保存的进度继续。'}</div>
           ${btn('pause','pause',pausing?'正在暂停…':'暂停任务','',pausing?'disabled':'')}`:''}
        ${resume?`<div class="fineprint">${ic('info')}已保存的译文和校订会保留。</div><div class="buttonrow">${btn('resume','play',d.only_export?'继续导出':d.provider==='colab'?'重新预览待发文字':'继续本机翻译','primary',d.original?'':'disabled')}${d.available?pdfLink(d,'打开上一版'):''}${d.canRestore?btn('restore','','返回上一版'):''}</div>`:''}
        ${ready(d)?`<div class="stats"><div><small>总页数</small><b>${d.pages}</b></div><div><small>排入文字块</small><b>${fmt(d.blocks)}</b></div><div><small>中文字符</small><b>${fmt(d.characters)}</b></div></div>
          <div class="buttonrow">${btn('read','book','对照校阅','primary')}${btn('folder','folder','打开输出目录')}${pdfLink(d)}</div>`:''}
      </div>`;
}
async function environment(){
    const e=state.env=await api('/api/environment');
    const kv=(k,v)=>`<div class="kv"><span>${k}</span><strong>${v}</strong></div>`;
    const good=v=>v?'<span class="ok">可用</span>':'<span class="caution">缺失</span>';
    modal('本机环境',`<div class="callout">本机模式可以断网运行。Colab 是可选的联网翻译方式，须先在本机预览文字并确认预算。</div>
    <div style="margin:12px 0">${kv('翻译模型',esc(e.model))}${kv('翻译模型大小',e.modelSize?bytes(e.modelSize):good(false))}${kv('校译模型',e.editorSize?esc(e.editor):good(false))}${kv('校译模型大小',e.editorSize?bytes(e.editorSize):'—')}${kv('推理程序',good(e.engine))}
      ${kv('精细识别与版面分析',good(e.ocr))}${kv('快速识别',good(e.tiny))}${kv('内嵌中文字体',good(e.fonts))}${kv('磁盘剩余',bytes(e.free))}${kv('Colab CLI（选用）',e.colab?'已安装，登录状态待连接时核实':'未找到') }${kv('云端模型',esc(e.cloudModel))}</div>
    <details><summary>查看文件位置</summary><small>输出目录</small><code>${esc(e.outDir)}</code><small>复用的 OCR 模型</small><code>${esc(e.ocrDir)}</code><small>Python 运行环境</small><code>${esc(e.python)}</code></details>`,btn('close','','关闭','primary'));
}


function bookMode(d,m){
    const s=state.book;
    return `<div class="choice" aria-label="阅读方式">${(d.available&&d.original?[['source','原文'],['zh','中文'],['pair','对照']]:[[m,d.original?'原文':'中文']]).map(([k,t])=>`<button data-do="bookmode" data-mode="${k}" class="${k===s.mode?'chosen':''}" aria-pressed="${k===s.mode}">${t}</button>`).join('')}</div>`;
}
function canEdit(d){return ready(d)&&d.original}
function renderReader(d,source){
    const s=state.book={
       page:1, mode:source||!d.available?'source':d.original?(innerWidth>740?'pair':'zh'):'zh',
       zoom:1, rail:innerWidth>=960, drawer:'', rev:0, request:0,
       info:null, selected:null, drawing:false, touched:false, audit:[], sync:true, dirtyPages:new Set()
    };
    if(!d.original&&!d.available){go('task',d.id);return}
    if(!d.original)s.mode='zh';
    main.innerHTML=`<section class="reader">
      <div class="readerhead">
        <div class="row min0">${icon('back','back',source?'返回任务':'返回文档库')}<b class="title ellipsis" title="${esc(d.name)}">${esc(d.name)}</b><div id="readstatus">${status(d)}</div></div>
        <div class="buttonrow" id="readbuttons">${readerButtons(d,source)}</div>
      </div>
      <div class="readtools">
        <div class="inline">
          ${icon('rail','panels','显示或收起缩略图','id="railBtn" aria-pressed="'+s.rail+'"')}
          ${d.available&&!busy(d)?icon('find','search','查找原文或译文（Ctrl+F）','id="find-button"'):''}
          <div class="sep"></div>${icon('prev','prev','上一页（←）','id="prev"')}
          <input id="pageno" aria-label="页码" type="number" min="1" max="${d.pages}" step="1" value="1">
          <span class="pagetotal">/ ${d.pages}</span>
          ${icon('next','next','下一页（→）','id="next"')}
        </div>
        <div id="modes">${bookMode(d,s.mode)}</div>
        <div class="inline zoom-controls">
          ${icon('minus','minus','缩小')}<span id="zoomvalue">100%</span>${icon('plus','plus','放大')}
          <div class="sep"></div>${icon('fit','fit','适合整页')}${icon('width','width','适合宽度')}
          ${icon('sync','sync','同步滚动','id="sync" aria-pressed="true"')}
        </div>
      </div>
      <div class="book">
        <aside class="rail" ${s.rail?'':'hidden'}><div class="caption"><strong>页面</strong>${icon('rail','close','收起缩略图')}</div><div class="thumbs"></div></aside>
        <div class="desk"></div>
        <aside class="drawer" hidden><div class="caption"></div><div class="panelbody"></div></aside>
      </div>
      <div class="footbar"><div id="footnote" class="ellipsis"></div><span class="inline" id="footaction"></span></div>
    </section>`;
    s.from=source?'task':'library';
    paintThumbs();renderPage();
    if(d.available)api(endpoint(d.id,'audit')).then(records=>{
        if(state.book!==s)return;
        s.audit=records;
        // The first preview and the exported audit load independently.
        // Attach hotspots in place without moving the reader's viewport.
        $$('.paper-links').forEach(layer=>layer.innerHTML=paperLinks(d,s));
        paintThumbs();footer();
    }).catch(fail)
}
function readerButtons(d,source){
    if(!d.available)return btn('task',busy(d)?'clock':'arrow',busy(d)?'返回进度':'返回翻译设置','primary small');
    return (canEdit(d)?btn('edit','edit','校订文字','small','id="edit-button"'):'')+
    (d.modified?btn('export','save','导出修订','primary small'):pdfLink(d))+
    btn('folder','folder','输出目录','small');
}
function auditFlags(a){
    return a?[...a.warnings.map(([i,w])=>[i,w.join('、')]),...a.geometry.map(e=>[e[0],e[e.length-1]+(e.length>2?' · 关联 #'+e[1]:'')]),
        ...(a.missing_glyphs?[[0,'字形缺失 '+a.missing_glyphs]]:[])]:[];
}
function paintThumbs(){
    const d=current(),s=state.book,rail=$('.thumbs');
    if(!rail)return;
    const y=rail.scrollTop;
    rail.innerHTML=Array.from({length:d.pages},(_,idx)=>{
        const i=idx+1;
        const flagged=auditFlags(s.audit[idx]).length;
        const [w,h]=s.audit[idx]?.size||[595,842],aspect=Math.max(.2,Math.min(w/h,5));
        return `<button data-do="jump" data-page="${i}" class="${i===s.page?'here':''}" aria-label="第 ${i} 页${flagged?'，有提示':''}"><img style="--ratio:${aspect}" loading="lazy" decoding="async" src="${imgurl(d,i,d.available?'zh':'source',172)}" alt=""><span>${i}${flagged?'<i class="alertdot"></i>':''}</span></button>`;
    }).join('');
    rail.scrollTop=y;
    rail.querySelector('.here')?.scrollIntoView({block:'nearest'});
}
function footer(){
    const s=state.book, d=current();
    if(!s||!d||!$('#footnote'))return;
    const a=s.audit[s.page-1],flags=auditFlags(a),dirty=s.dirtyPages.has(s.page);
    let note=a?(a.translated_frames+' 个译文块 · '+a.photos+' 个图片与图表区域'+(a.note?'　'+a.note:'')):'使用 ← → 键翻页，或输入页码跳转';
    if(s.drawer!=='edit'&&readingTargets(d,s).length)note+='　点击版面上的“下转”或“上接”可跳到对应段落';
    if(s.drawing)note='在中文页上拖动鼠标，框选要补排的范围';
    else if(dirty || d.modified)note='校订已存入本机草稿，导出修订后会更新 PDF 和检查结果';
    $('#footnote').textContent=note;$('#footnote').title=note;
    $('#footaction').innerHTML=a?link('audit',flags.length?'flag':'check',flags.length?('本页 '+flags.length+' 条提示'):'查看检查记录'):'';
}
function readingTargets(d,s){
    if(!d?.available||d.modified||s.dirtyPages?.size)return [];
    const a=s.audit?.[s.page-1];
    return (a?.reading_links||[]).filter(l=>Array.isArray(l.area)&&l.area.length===4&&
        l.area.every(Number.isFinite)&&l.area[0]>=0&&l.area[1]>=0&&l.area[2]<=a.size[0]&&l.area[3]<=a.size[1]&&
        l.area[2]>l.area[0]&&l.area[3]>l.area[1]&&Number.isInteger(l.target)&&l.target>0&&l.target<=d.pages&&
        l.target!==s.page&&s.audit[l.target-1]?.reading_links?.some(q=>q.tag===l.target_tag&&
        q.target===s.page&&q.target_tag===l.tag&&q.forward!==l.forward));
}
function readingLabel(l){
    return (l.forward?'继续阅读':'返回上文')+' · 第 '+l.target+' 页';
}
function paperLinks(d,s){
    return readingTargets(d,s).map(l=>{
        const label=esc(readingLabel(l)+(l.excerpt?'　'+l.excerpt:''));
        return `<button type="button" class="reading-link" data-do="reading" data-tag="${Number(l.tag)}" style="${areaStyle(l.area,s.audit[s.page-1].size)}" title="${label}" aria-label="${label}"${s.drawer==='edit'?' hidden':''}></button>`;
    }).join('');
}
function paperSide(d,s,kind){
    return s.mode==='pair'&&kind==='source'&&sideAvailable(d,s.left)?s.left:kind;
}
function referenceHead(d,s){
    const available=Object.keys(comparisonNames).filter(k=>sideAvailable(d,k));
    if(!available.length)return '英文原件';
    const value=paperSide(d,s,'source');
    return `<select id="reference-edition" aria-label="左侧对照版本" title="选择对照版本，右侧始终为当前中文版">
        <option value="source">英文原件</option>
        ${available.map(k=>`<option value="${k}"${k===value?' selected':''}>${comparisonNames[k]}</option>`).join('')}
    </select><span class="edition-link">${referenceLink(d,s)}</span>`;
}
function referenceLink(d,s){
    const k=paperSide(d,s,'source');
    if(k==='source')return '';
    const label='打开'+comparisonNames[k]+' PDF · 第 '+s.page+' 页';
    return `<a target="_blank" rel="noopener" href="${endpoint(d.id,'compare/'+k)}?version=${d.comparisons[k]}#page=${s.page}" title="${label}" aria-label="${label}">${ic('export')}</a>`;
}
function switchReference(value){
    const d=current(),s=state.book;
    if(!d||s?.mode!=='pair'||(value!=='source'&&!sideAvailable(d,value)))return;
    const pane=$('.pane[data-kind=source]');if(!pane)return;
    // Preserve scroll, zoom and any open editor, including unsaved input.
    const img=$('img',pane),zone=$('.paperzone',pane);
    if(img.naturalWidth&&img.naturalHeight)img.style.aspectRatio=img.naturalWidth+'/'+img.naturalHeight;
    s.left=value;
    pane.dataset.version=value;
    zone.setAttribute('aria-label',(comparisonNames[value]||'英文原件')+'第 '+s.page+' 页');
    $('.edition-link',pane).innerHTML=referenceLink(d,s);
    img.src=imgurl(d,s.page,value,Number(img.dataset.w)||1800,s.rev);
}
function paperHTML(d,s,kind){
    const width=s.zoom<1.4?1800:s.zoom<2.35?2420:3300;
    const version=paperSide(d,s,kind);
    return `<div class="pane" data-kind="${kind}" data-version="${version}">
       ${s.mode==='pair'?`<div class="panetop">${kind==='zh'?(sideAvailable(d,'automatic')?'当前中文版':'中文译文')+(d.modified?' · 含草稿':''):referenceHead(d,s)}</div>`:''}
       <div class="paperzone" tabindex="0" aria-label="${kind==='zh'?'中文版':comparisonNames[version]||'英文原件'}第 ${s.page} 页"><div class="sheet loading">
           <img draggable="false" data-w="${width}" alt="第 ${s.page} 页" src="${imgurl(d,s.page,version,width,s.rev)}">
           <div class="paper-links">${paperLinks(d,s)}</div><div class="find-overlay"></div>${kind==='zh'?'<div class="boxes" hidden></div>':''}
       </div></div></div>`;
}
function syncScroll(panes){
    let leader=null;
    const sync=(from,to)=>{
        if(!state.book?.sync||leader===to)return;
        leader=from;
        const s=(val,a,b)=>val/Math.max(1,a)*b;
        to.scrollTop=s(from.scrollTop,from.scrollHeight-from.clientHeight,to.scrollHeight-to.clientHeight);
        to.scrollLeft=s(from.scrollLeft,from.scrollWidth-from.clientWidth,to.scrollWidth-to.clientWidth);
        requestAnimationFrame(()=>requestAnimationFrame(()=>{if(leader===from)leader=null}));
    };
    if(panes.length===2){
        panes.forEach((el,i)=>{
            el.onscroll=()=>sync(el,panes[1-i]);
            el.onwheel=el.onpointerdown=()=>leader=null;
        })
    }
}
function scalePanes(zoom,keep=true){
    const s=state.book;if(!s||!$('.desk'))return;
    const panes=$$('.paperzone');
    const a=panes[0];if(!a)return;
    const img=$('img',a);if(!img)return;
    if(zoom==='fit'&&(!img.naturalWidth||!img.naturalHeight)){
        const rev=s.request;
        img.addEventListener('load',()=>{if(s===state.book&&rev===s.request)scalePanes('fit',false)},{once:true});
        return;
    }
    const space=2*parseFloat(getComputedStyle(a).paddingLeft),ww=a.clientWidth-space;
    if(ww<=0)return;
    if(zoom==='fit')zoom=Math.min(1,(a.clientHeight-space)*img.naturalWidth/Math.max(img.naturalHeight,1)/ww);
    if(!Number.isFinite(zoom))zoom=1;
    s.zoom=Math.min(5,Math.max(.12,zoom));
    const anchors=panes.map(el=>[(el.scrollLeft+el.clientWidth*.5)/el.scrollWidth,(el.scrollTop+el.clientHeight*.35)/el.scrollHeight]);
    panes.forEach(el=>{$('.sheet',el).style.width=Math.max(48,(el.clientWidth-space)*s.zoom)+'px'});
    panes.forEach((el,i)=>{
        const [x,y]=anchors[i];el.scrollLeft=keep?x*el.scrollWidth-el.clientWidth*.5:0;
        el.scrollTop=keep?y*el.scrollHeight-el.clientHeight*.35:0;
    });
    $('#zoomvalue').textContent=Math.round(s.zoom*100)+'%';
    $('[data-do="minus"]').disabled=s.zoom<=.12;$('[data-do="plus"]').disabled=s.zoom>=4.999;
    for(const el of panes){
        const pic=$('img',el);const res=s.zoom>2.35?3300:s.zoom>1.38?2420:1800;
        if(pic.naturalWidth>0&&pic.naturalWidth<res*.94&&Number(pic.dataset.w||1800)<res){
            const d=current(),v=paperSide(d,s,el.parentElement.dataset.kind);
            pic.dataset.w=res;pic.src=imgurl(d,s.page,v,res,s.rev)
        }
    }
}
function renderPage(restore,landing=null){
    const s=state.book,d=current();if(!s||!d)return;
    const page=s.page;
    $('#pageno').value=page;$('#prev').disabled=page===1;$('#next').disabled=page===d.pages;
    $('#sync').hidden=s.mode!=='pair';$('#sync').classList.toggle('active',s.sync);
    $('#modes').innerHTML=bookMode(d,s.mode);
    $('#railBtn').classList.toggle('active',s.rail);
    $$('.thumbs button').forEach(btn=>btn.classList.toggle('here',Number(btn.dataset.page)===page));
    $('.thumbs .here')?.scrollIntoView({block:'nearest'});
    const kinds=s.mode==='pair'?['source','zh']:[s.mode];
    $('.desk').innerHTML=kinds.map(k=>paperHTML(d,s,k)).join('');
    const panes=$$('.paperzone');
    const request=++s.request;
    for(const el of panes){
        const img=$('img',el);
        img.onload=()=>{
            if(s!==state.book||request!==s.request||!$('.sheet',el).classList.contains('loading'))return;
            $('.sheet',el).classList.remove('loading');
            if(landing!==null){
                requestAnimationFrame(()=>{
                    if(state.book!==s||request!==s.request)return;
                    const tag=$('.reading-link[data-tag="'+landing+'"]',el);
                    if(!tag)return;
                    const sheet=$('.sheet',el);
                    el.scrollLeft=sheet.offsetLeft+tag.offsetLeft+tag.offsetWidth/2-el.clientWidth*.5;
                    el.scrollTop=sheet.offsetTop+tag.offsetTop-el.clientHeight*.27;
                    tag.classList.add('arrival');
                });
            }
            if(restore){
                const [top,left]=restore;
                el.scrollTop=top*el.scrollHeight;el.scrollLeft=left*el.scrollWidth;
            }
        };
        img.onerror=()=>{if(s===state.book&&request===s.request)toast('第 '+page+' 页预览加载失败，请刷新重试。',true)};
        if(img.complete&&img.naturalWidth)img.onload();
    }
    scalePanes(s.zoom,false);syncScroll(panes);footer();
    if(s.match?.page===page)markMatch(false);
    if(s.drawer==='edit')showEdit(s.selected).catch(fail);
    if(s.drawer==='audit')showAudit();
}
function scrollPosition(){
    const el=$('.pane[data-kind=zh] .paperzone')||$('.paperzone');
    return el?[el.scrollTop/el.scrollHeight,el.scrollLeft/el.scrollWidth]:null;
}
function setRail(show){
    const s=state.book;
    s.rail=show;$('.rail').hidden=!show;
    $('#railBtn').classList.toggle('active',s.rail);$('#railBtn').setAttribute('aria-pressed',String(show));
    scalePanes(s.zoom);
    if(show)$('.thumbs .here')?.scrollIntoView({block:'nearest'});
}
async function changePage(next,landing=null){
    const s=state.book,d=current();if(!s||!d)return;
    const p=Math.max(1,Math.min(d.pages,Math.round(Number(next))||s.page));$('#pageno').value=s.page;
    if(p===s.page||!await allowLeave())return;
    s.page=p;s.selected=null;s.info=null;s.drawing=false;s.match=null;
    if(innerWidth<=860)setRail(false);
    renderPage(null,landing);
}
function drawer(kind,title,content){
    const s=state.book;
    s.drawer=kind;
    $('.drawer').hidden=!kind;
    if(kind){
        $('.drawer .caption').innerHTML='<b>'+title+'</b>'+icon('closedrawer','close','关闭侧栏');
        $('.panelbody').innerHTML=content;$('.panelbody').scrollTop=0;
    }
    $('#edit-button')?.classList.toggle('active',kind==='edit');
    $('#find-button')?.classList.toggle('active',kind==='find');
    if(kind!=='find'){
        clearTimeout(s.lookupTimer);s.lookupVersion=(s.lookupVersion||0)+1;
        s.match=null;$$('.find-overlay').forEach(el=>el.innerHTML='');
    }
    const boxes=$('.boxes');if(boxes)boxes.hidden=kind!=='edit';
    $$('.reading-link').forEach(t=>t.hidden=kind==='edit');
    if(kind&&innerWidth<=860)setRail(false);
    scalePanes(s.zoom);
}
function openFind(){
    const s=state.book;
    if(!s||!current()?.available||busy(current()))return;
    s.selected=null;s.drawing=false;
    const last=s.queryBook||{q:'',scope:'both',part:0};
    drawer('find','查找原文或译文',`<div class="find-bar"><label class="search">${ic('search')}<input id="book-query" aria-label="在全文中查找" type="search" autocomplete="off" spellcheck="false" maxlength="120" value="${esc(last.q)}" placeholder="输入词语或人名"></label>
        <select id="book-scope" aria-label="查找范围">${[['both','中英文'],['src','原文'],['zh','译文']].map(([v,t])=>`<option value="${v}" ${v===last.scope?'selected':''}>${t}</option>`).join('')}</select></div>
        ${Object.keys(comparisonNames).some(k=>sideAvailable(current(),k))?'<p class="subtle find-note">查找范围为英文原件和当前中文版，左侧测试稿仅供对照。</p>':''}
        <div id="find-list" aria-live="polite"></div>`);
    const field=$('#book-query');field.focus();field.select();
    lookup(last.part);footer();
}
function lookup(part=0,delay=0){
    const s=state.book,d=current(),list=$('#find-list');
    if(!list||!s||s.drawer!=='find')return;
    clearTimeout(s.lookupTimer);
    const v=s.lookupVersion=(s.lookupVersion||0)+1;
    const q=$('#book-query').value.trim(),scope=$('#book-scope').value;
    s.queryBook={q,scope,part};s.hits=[];s.match=null;markMatch(false);
    if(!q){
        list.innerHTML='<p class="subtle find-note">可查找标题、正文、图注或表格文字。按文字框匹配，忽略英文大小写。照片内未经识别的字样不参与查找。</p>';
        return;
    }
    list.innerHTML='<p class="subtle find-note">正在查找…</p>';
    const valid=()=>s===state.book&&s.drawer==='find'&&v===s.lookupVersion;
    s.lookupTimer=setTimeout(async()=>{
        if(!valid())return;
        try{
            const data=await api(endpoint(d.id,'find'),{q,scope,part});
            if(!valid())return;
            if(!data.matches.length&&part>0){lookup();return}
            s.hits=data.matches;
            list.innerHTML=findHTML(d,data);
            $('.panelbody').scrollTop=0;
        }catch(e){if(valid())list.innerHTML='<p class="errorbox">'+esc(e.message)+'</p>'}
    },delay);
}
function findHTML(d,data){
    const snippet=a=>esc(a[0])+(a[1]?'<mark>'+esc(a[1])+'</mark>':'')+esc(a[2]);
    const count=data.total?`共 ${fmt(data.total)} 处，分布在 ${data.pages} 页${data.dirty?'，含已存草稿':''}`:'没有找到。可换用较短的词，或切换查找范围。';
    return `<p class="subtle find-note">${count}</p>`+
        (data.parts>1?`<div class="between find-pages">${icon('find-prev','prev','上一批匹配',data.part?'':'disabled')}<span>第 ${data.part+1} / ${data.parts} 组</span>${icon('find-next','next','下一批匹配',data.part+1<data.parts?'':'disabled')}</div>`:'')+
        data.matches.map((x,i)=>`<div class="find-result" data-hit="${i}"><button data-do="find-show" data-i="${i}">
        <b>第 ${x.page} 页 · ${roles[x.role]||'文字'} #${x.id}</b><span lang="en">${snippet(x.src)}</span><span>${snippet(x.zh)||'此处保留原样'}</span></button>
        ${canEdit(d)?`<button class="link" data-do="find-edit" data-i="${i}">定位校订 ${ic('next')}</button>`:''}</div>`).join('');
}
function markMatch(locate){
    const s=state.book,b=s?.match;
    if(!s)return;
    $$('.find-result').forEach(row=>row.classList.toggle('here',!!b&&s.hits?.[Number(row.dataset.hit)]===b));
    $$('.find-overlay').forEach(el=>el.innerHTML=b&&b.page===s.page?`<i style="${areaStyle(b.b,b.size)}"></i>`:'');
    if(!b||!locate||b.page!==s.page)return;
    const rev=s.request,[l,t,r,u]=b.b,[w,h]=b.size;
    if(s.zoom<1.3&&r-l<w*.37)scalePanes(1.55,false);
    const center=()=>{
        if(s!==state.book||s.request!==rev||s.match!==b)return;
        for(const el of $$('.paperzone')){
            const sheet=$('.sheet',el);
            el.scrollLeft=sheet.offsetLeft+(l+r)/2/w*sheet.clientWidth-el.clientWidth*.5;
            el.scrollTop=sheet.offsetTop+Math.min((t+u)/2/h*sheet.clientHeight,t/h*sheet.clientHeight+el.clientHeight*.25)-el.clientHeight*.42;
        }
    };
    requestAnimationFrame(center);
    for(const img of $$('.paperzone img'))if(!img.complete)img.addEventListener('load',center,{once:true});
}
async function showMatch(index,edit){
    const s=state.book,b=s?.hits?.[index];if(!b||s.drawer!=='find')return;
    if(s.page!==b.page)await changePage(b.page);
    if(s!==state.book||s.page!==b.page||s.drawer!=='find'||s.hits?.[index]!==b)return;
    if(edit)return showEdit(b.id,true);
    if(innerWidth<=860)drawer('','','');
    s.match=b;markMatch(true);
}
function flagButton(a,id,label,d){
    const gap=id<0&&a.gaps?.[-id-1];
    const enabled=(id>0||gap)&&canEdit(d);
    const prefix=id>0?'#'+id+'　':gap?'定位补排 · ':'';
    return `<button class="auditline" data-do="${gap?'gap':'locate'}" data-block="${id}" ${enabled?'':'disabled'}>${prefix}${esc(label)} ${enabled?ic('next'):''}</button>`;
}
async function locateGap(id){
    const s=state.book,d=current(),area=s.audit[s.page-1]?.gaps?.[-id-1];
    if(!area||!canEdit(d)||!await allowLeave())return;
    const page=s.page;
    s.drawing=false;
    if(!s.info)await showEdit();
    if(s!==state.book||page!==s.page||!s.info||s.drawer!=='edit'&&s.drawer!=='audit')return;
    const previous=s.info.blocks.find(q=>q.manual&&q.b.every((v,k)=>Math.abs(v-area.b[k])<=2));
    if(previous)return showEdit(previous.id,true);
    s.newBlock={b:[...area.b],id:0,manual:true,zh:'',align:'left'};
    await showEdit(0,true);
}
function showAudit(){
    const s=state.book,a=s.audit[s.page-1],d=current();if(!a)return;
    s.selected=null;s.drawing=false;
    const flags=auditFlags(a);
    const row=(name,n)=>`<div class="kv"><span>${name}</span><strong>${n}</strong></div>`;
    const alerts=s.audit.filter(v=>auditFlags(v).length);
    const links=readingTargets(d,s);
    drawer('audit','导出检查',`<div class="callout">${d.modified?'以下数字对应上次导出的 PDF，修订草稿尚未纳入。':'已核对成品页数、页面尺寸和中文文字层。提示用于定位疑点，不代表译意一定正确。'}</div>
      <h3>第 ${s.page} 页</h3>
      ${row('识别文字框',a.ocr)}${row('排入译文块',a.translated_frames)}${row('中文字符',fmt(a.characters))}
      ${row('回读缺字',a.lost)}${row('排版冲突',a.geometry.length)}
      ${a.note?'<p class="subtle">'+esc(a.note)+'</p>':''}
      ${links.length?'<h3>跨页阅读</h3>'+links.map(l=>`<button class="auditline" data-do="reading" data-tag="${Number(l.tag)}"><span>${readingLabel(l)}<br><small>${esc(l.excerpt||'')}</small></span>${ic('next')}</button>`).join(''):''}
      ${Object.keys(a.kept).length?'<h3>保留原样的识别框</h3>'+Object.entries(a.kept).map(([k,n])=>row(esc(k),n)).join(''):''}
      <h3>本页提示</h3>${!flags.length?'<p class="subtle">本页没有自动检查提示。</p>':flags.map(([id,t])=>flagButton(a,id,t,d)).join('')}
      <h3>有提示的页面 · ${alerts.length}</h3><div class="buttonrow">${alerts.map(v=>btn('jump','',v.page,'small','data-page="'+v.page+'"')).join('')||'<small>没有其他提示</small>'}</div>`);
    footer();
}


const roles={body:'正文',sub:'小标题',caption:'图说',by:'署名',title:'标题',running:'页眉',nav:'转版提示',credit:'图片署名',small:'小字',rubric:'栏目'};
function areaStyle(a,size){
    const [x,y,X,Y]=a,[w,h]=size;
    return `left:${100*x/w}%;top:${100*y/h}%;width:${100*(X-x)/w}%;height:${100*(Y-y)/h}%`;
}
function renderBoxes(){
    const s=state.book,zone=$('.boxes');if(!zone||!s.info)return;
    zone.hidden=false;zone.classList.toggle('drawingmode',s.drawing);
    zone.innerHTML=s.info.blocks.map(b=>{
        const title=(roles[b.role]||'文字')+' #'+b.id+' · '+b.src.slice(0,65);
        return `<button class="${b.flags?.length?'marked ':''}${s.selected===b.id?'focused':''}" data-do="block" data-block="${b.id}" data-keep="${Boolean(b.retain)}" aria-label="${esc(title)}" title="${esc(title)}" style="${areaStyle(b.b,s.info.size)}"></button>`
    }).join('');
}
function compareNames(b,blocks){
    if(!b.variants?.length)return '';
    // Pull the other passage from the same revision. Never propose a global
    // replacement, as names are sometimes omitted or refer to different people.
    const notes=b.variants.map(v=>{
        const other=blocks.find(r=>r.id===v.block);
        if(!other||other.retain||other.id===b.id)return '';
        return `<details class="name-check">
          <summary>${esc(v.src)} · 对照第 ${other.id} 框</summary>
          <p>${v.kind==='publication'?`本页页眉写的是“${esc(v.form)}”。请核对正文里的简称指本报还是另一家媒体。`:`同页这段用了“${esc(v.form)}”。请结合语境判断，两处也可能指不同对象。`}</p>
          <div lang="en">${esc(other.src)}</div><p>${esc(other.zh)}</p>
          <button class="link" data-do="locate" data-block="${other.id}">定位到第 ${other.id} 框 ${ic('next')}</button>
        </details>`;
    });
    return notes.join('');
}
function editBody(b){
    const s=state.book;
    if(!b)return `<p>在中文页面上点选一个文字框，即可对照原文修改。</p><p class="subtle" style="margin:9px 0 16px">绿色边框标出译文位置，橙色边框表示有检查提示。</p>
        ${btn('draw','box',s.drawing?'取消框选':'框选漏译区域','wide')}
        <p class="smalltext muted" style="margin:10px 0">${s.drawing?'请在中文页面拖动鼠标框选。':'如有漏译，框出原文字的位置后，可让本机重新识别并翻译。'}</p>
        ${s.info.note?'<div class="callout">'+esc(s.info.note)+'</div>':''}
        <h3>本页文字 · ${s.info.blocks.length}</h3>
        ${s.info.blocks.map(r=>`<button class="snippet" data-do="locate" data-block="${r.id}"><small>${roles[r.role]||'补排'} · ${r.id}</small><span class="ellipsis">${esc(r.retain?r.src:r.zh)}</span></button>`).join('')}`;
    const fresh=b.id===0;
    return `<div class="between"><button class="link" data-do="unselect">${ic('back')}全部文字</button><small>${fresh?'新建补排':(roles[b.role]||'补排')+' · #'+b.id}</small></div>
      ${!fresh&&!b.manual?'<h3>英文原文</h3><div class="sourcecopy">'+esc(b.src)+'</div>':'<div class="callout">框选范围将被覆盖，请避开照片、分隔线及相邻文字。先预览，再决定是否保存。</div>'}
      <details class="suggest" ${fresh?'open':''}><summary>${b.manual?'识别并翻译选区':'校正识别或重新翻译'}</summary>
        <label for="transcript">供翻译使用的原文</label>
        <textarea id="transcript" rows="3" maxlength="3200" placeholder="识别选区，或直接输入英文" spellcheck="false">${esc(b.transcript||(b.src==='手动补排'?'':b.src)||'')}</textarea>
        <div class="buttonrow">${b.manual?btn('recognize','focus','本机识别并翻译','small'):''}${btn('suggest','sync','本机重译此段','small')}</div>
        <div id="suggestion" aria-live="polite"></div>
      </details>
      ${b.flags?.length?'<p class="caution" style="margin-top:10px">'+esc(b.flags.join('、'))+'</p>':''}
      ${compareNames(b,s.info.blocks)}
      <h3><label for="translation">中文译文</label></h3>
      <textarea id="translation" maxlength="6000" rows="${Math.max(4,Math.min(11,Math.ceil((b.zh||'').length/17)+1))}" placeholder="输入这段文字的中文译文" spellcheck="false" ${b.retain?'disabled':''}>${esc(b.zh||'')}</textarea>
      <div class="between"><small>可手动换行</small><small id="textlength">${(b.zh||'').length} 字</small></div>
      <div class="fontline"><label for="fontface">字体</label><select id="fontface">${[['','跟随原版'],['Song','宋体'],['Strong','粗宋体'],['Sans','常规黑体'],['Hei','粗黑体']].map(([v,t])=>`<option value="${v}" ${v===b.face?'selected':''}>${t}</option>`).join('')}</select></div>
      <h3>文字对齐</h3><div class="choice" role="group" aria-label="文字对齐">${[['left','左对齐'],['center','居中'],['right','右对齐']].map(([k,t])=>`<button data-do="align" data-align="${k}" class="${k===(b.align||'left')?'chosen':''}" aria-pressed="${k===(b.align||'left')}">${t}</button>`).join('')}</div>
      <h3 class="between"><label for="scale">字号比例</label><span id="scalenum">${Math.round((b.scale||1)*100)}%</span></h3>
      <input id="scale" type="range" min="70" max="135" step="1" value="${Math.round((b.scale||1)*100)}">
      <small>文字放不下时会自动缩小，以免越出原栏。</small>
      ${!b.manual&&!fresh?`<label class="checkrow"><input type="checkbox" id="retain" ${b.retain?'checked':''}>保留此处原文</label>`:''}
      <div class="savebar"><div class="buttonrow">${btn('save','save','保存并预览','primary')}${!fresh?btn('reset','sync',b.manual?'删除补排':'撤销校订','small'):''}</div>
      <small>保存后请点击“导出修订”，更新整份 PDF。</small></div>`;
}
async function showEdit(id=null,locate=false){
    const s=state.book,d=current();
    if(!canEdit(d))return;
    if(s.mode==='source'){
        s.mode=innerWidth>1100?'pair':'zh';s.drawer='';renderPage(scrollPosition())
    }
    if(!s.info){
        const page=s.page,rev=s.rev;
        drawer('edit','校订文字','<span class="spinner"></span>');
        const info=await api(endpoint(d.id,'blocks/'+page));
        if(s!==state.book||s.drawer!=='edit'||page!==s.page||rev!==s.rev)return;
        s.info=info;
    }
    s.selected=id;s.touched=false;
    const b=s.info.blocks.find(b=>b.id===id) || (id===0?s.newBlock:null);
    drawer('edit','校订文字',editBody(b));renderBoxes();
    if(b&&id===0&&s.newBlock){
        const box=document.createElement('i');box.className='drawing';box.style=areaStyle(b.b,s.info.size);$('.boxes').append(box);
        $('#translation').focus();
    }
    if(locate&&b)jumpToBox(b);
    footer();
}
function jumpToBox(b){
    const s=state.book;
    const zone=$('.pane[data-kind=zh] .paperzone');if(!zone)return;
    const [x,y,X,Y]=b.b,[w,h]=s.info.size,rev=s.request;
    if(s.zoom<1.35&&b.b[2]-b.b[0]<w*.37)scalePanes(1.65,false);
    const center=()=>{
        if(s!==state.book||s.request!==rev||s.selected!==b.id)return;
        for(const el of s.sync?$$('.paperzone'):[zone]){
            const sheet=$('.sheet',el);
            if(!sheet)continue;
            el.scrollTo({left:sheet.offsetLeft+(x+X)/2/w*sheet.clientWidth-el.clientWidth*.5,
                top:sheet.offsetTop+(y+Y)/2/h*sheet.clientHeight-el.clientHeight*.43,behavior:'instant'});
        }
    };
    center();requestAnimationFrame(()=>requestAnimationFrame(center));
    for(const pic of $$('.paperzone img'))if(!pic.complete)pic.addEventListener('load',center,{once:true});
}
function drawHandler(ev){
    const s=state.book;
    if(!s?.drawing||!ev.target.closest?.('.boxes')||ev.button!==0)return;
    const el=ev.target.closest('.boxes'), rect=el.getBoundingClientRect();
    const [w,h]=s.info.size, point=e=>[Math.round(Math.max(0,Math.min(1,(e.clientX-rect.x)/rect.width))*w),Math.round(Math.max(0,Math.min(1,(e.clientY-rect.y)/rect.height))*h)];
    const [x,y]=point(ev);
    const box=document.createElement('i');box.className='drawing';
    ev.preventDefault();el.append(box);el.setPointerCapture(ev.pointerId);
    let a;
    const move=e=>{
        const [X,Y]=point(e);a=[Math.min(X,x),Math.min(Y,y),Math.max(X,x),Math.max(Y,y)];
        box.style=areaStyle(a,s.info.size);
    };
    const stop=e=>{
        el.onpointermove=el.onpointerup=el.onpointercancel=null;box.remove();move(e);
        if(e.type==='pointercancel'||a[2]-a[0]<14||a[3]-a[1]<8)return toast('框选范围太小，请重新拖动。');
        s.drawing=false;s.newBlock={b:a,id:0,manual:true,zh:'',align:'left'};
        showEdit(0).catch(fail);
    };
    el.onpointermove=move;el.onpointerup=stop;el.onpointercancel=stop;
}
async function suggestTranslation(scan){
    const s=state.book,d=current();
    const area=$('#suggestion'),transcript=$('#transcript');
    if(!area||!transcript||s.proposing)return;
    const block=s.selected===0?s.newBlock:s.info.blocks.find(b=>b.id===s.selected);
    if(!block)return;
    const src=transcript.value.trim();
    if(!scan&&!src){transcript.focus();return toast('请先填写一段英文。',true)}
    if(d.editionProvider==='colab'&&!await ask('本机重译此段','这个按钮会在本机加载翻译模型，仅针对所选段落。也可以取消并直接编辑译文。','使用本机模型'))return;
    const buttons=$$('.suggest .buttonrow button');
    buttons.forEach(b=>b.disabled=true);transcript.readOnly=true;s.proposing=true;
    area.innerHTML='<span class="inline"><i class="spinner"></i>'+(scan?'正在识别选区并翻译…':'正在用本机模型翻译…')+'</span>';
    try{
        const v=await api(endpoint(d.id,'suggest/'+s.page),{scan,block:block.id,b:block.b,source:src});
        if(!area.isConnected)return;
        if(scan){transcript.value=v.source;s.touched=true}
        s.proposal=v.zh;
        area.innerHTML=`<div class="resultcopy"><strong>候选译文</strong><p>${esc(v.zh)}</p>${v.flags?.length?'<small>'+esc(v.flags.join('、'))+'</small>':''}${btn('accept','check','填入译文框','small')}</div>`;
    }catch(e){
        if(area.isConnected)area.textContent=e.message||'局部翻译失败，可以直接输入译文。';
    }finally{buttons.forEach(b=>b.disabled=false);transcript.readOnly=false;s.proposing=false}
}
async function saveEdit(reset=false){
    const s=state.book,d=current();if(!s||s.selected===null||s.saving)return;
    let patch={id:s.selected};
    if(reset){
        if(!await ask('撤销这处校订','这处文字会恢复到导入后首次生成的版本。手动补排的文字框会被删除。','确认撤销'))return;
        patch.action='reset';
    }else{
        const zh=$('#translation').value.trim(),retain=$('#retain')?.checked||false;
        if(!zh&&!retain){$('#translation').focus();return toast('请先填写中文译文。',true)}
        patch={...patch,zh,retain,align:$('[data-align].chosen').dataset.align,scale:Number($('#scale').value)/100,face:$('#fontface').value};
        const src=$('#transcript')?.value.trim(),cur=s.info.blocks.find(b=>b.id===s.selected);
        if(src&&src!==cur?.src)patch.transcript=src;
        if(!s.selected)patch.b=s.newBlock.b;
    }
    const page=s.page;
    s.saving=true;const save=$('[data-do=save]');save.disabled=true;
    const pos=scrollPosition();
    try{
        const result=await api(endpoint(d.id,'blocks/'+page),patch);
        if(state.book!==s)return;
        s.rev++;s.touched=false;s.info=null;s.selected=reset?null:result.id;s.dirtyPages.add(page);
        d.modified=true;
        $('#readstatus').innerHTML=status(d);$('#readbuttons').innerHTML=readerButtons(d,false);
        renderPage(pos);toast(reset?'已撤销这处校订，草稿已保存':'校订已保存，可继续编辑或导出修订');
    }finally{s.saving=false;save.disabled=false}
}
async function allowLeave(){
    const s=state.book;
    if(s?.saving){toast('正在保存校订，请稍候');return false}
    if(!s?.touched)return true;
    if(!await ask('这处修改尚未保存','离开会丢弃刚才编辑的文字。已保存的草稿会保留。','放弃这处修改','danger'))return false;
    s.touched=false;return true;
}


const pathFor=(view,id)=>'#'+view+(id?'/'+id:'');
function go(view,id=null){
    const hash=pathFor(view,id);
    if(hash===location.hash)route().catch(fail);
    else location.hash=hash;
}
async function route(){
    const serial=++routeSerial;
    const [target,id]=(location.hash.slice(1)||'home').split('/');
    if(!await allowLeave()){
        history.replaceState(null,'',pathFor(state.view,state.id));return;
    }
    if(serial!==routeSerial)return;
    const d=docById(id),view=d&&['read','task','source'].includes(target)?target:target==='library'?'library':'home';
    state.view=view;state.id=d?.id||null;state.book=null;state.config=null;state.plan=null;
    const reading=['read','source'].includes(view);
    document.body.classList.toggle('isreading',reading);
    $('#nav-home').classList.toggle('active',view==='home'||view==='task'&&d.state==='ready');
    $('#nav-library').classList.toggle('active',view==='library'||view==='task'&&d.state!=='ready');
    document.title=(d?d.name+' · ':view==='library'?'文档库 · ':'')+'印页 · PDF 排版翻译';
    window.scrollTo(0,0);
    if(view==='home')renderHome();
    if(view==='library')renderLibrary();
    if(view==='task')renderTask(d);
    if(reading)renderReader(d,view==='source');
}
async function refresh(){
    if(state.stopped||state.busy||state.book?.saving)return;
    const old=state.docs.map(d=>[d.id,d.updated,d.available,d.modified,d.state].join()).join('|');
    const previous=current();await fetchLibrary();
    if(state.stopped)return;
    const update=state.docs.map(d=>[d.id,d.updated,d.available,d.modified,d.state].join()).join('|');
    if(old===update)return;
    const d=current();
    if(state.view==='home'&&$('#recent'))$('#recent').innerHTML=recent();
    if(state.view==='library')filterLibrary();
    if(state.view==='task'&&d){
        if(previous&&busy(previous)&&ready(d)){
            toast('全部 '+d.pages+' 页已导出并完成回读');go('read',d.id);
        }else if(!state.book)renderTask(d);
    }
    if(state.book&&previous&&d&&d.state!==previous.state){
        $('#readstatus').innerHTML=status(d);
        $('#readbuttons').innerHTML=readerButtons(d,state.view==='source');
        if(ready(d))toast('已完成导出。返回文档库即可打开新版。')
    }
}
async function fileIn(file){
    if(!file||state.busy)return;
    if(!/\.pdf$/i.test(file.name))throw new Error('请选择 PDF 文件');
    if(!file.size||file.size>2*1024**3)throw new Error(file.size?'单份 PDF 不能超过 2 GB':'所选文件为空');
    if(!await allowLeave())return;
    state.busy=true;
    modal('导入 PDF',`<div class="inline"><i class="spinner"></i><p class="wrapany">正在检查 ${esc(file.name)}</p></div>`);
    try{
        const d=await api('/api/import?name='+encodeURIComponent(file.name),file);
        const known=docById(d.id);
        await fetchLibrary();dialog.close();
        state.query='';state.filter='all';
        go(ready(d)?'read':'task',d.id);
        if(known)toast(ready(d)?'已有同一份 PDF，已打开中文版':'已找到相同文件，沿用已保存的进度');
        else{clearTimeout(toastTimer);notice.className=''}
    }catch(e){dialog.close();throw e}
    finally{state.busy=false;input.value=''}
}
async function run(d,action){
    if(!d||state.busy)return;
    if(!await allowLeave())return;
    const options={action,mode:state.mode,enhance:state.enhance};
    if(action==='prepare-colab'&&cachedCloud(d))options.cachedOnly=true;
    if(action==='resume'&&d.provider==='colab'&&d.cachedMode===d.mode)options.cachedOnly=true;
    if(action==='confirm-colab'){
        const p=state.plan;
        if(!p||p.id!==d.id||d.state!=='preview')throw new Error('请重新预览待发文字');
        if(p.pending.length&&(!$('#cloud-ok').checked||!$('#cloud-limit').checkValidity()||!Number.isFinite($('#cloud-limit').valueAsNumber)))return;
        Object.assign(options,{model:p.model,token:p.token,preview:p.preview,confirmed:true,units:p.pending.length?$('#cloud-limit').valueAsNumber:1});
    }
    if(action==='start'&&state.provider==='colab')throw new Error('请先核对待发文字');
    if(action==='start'&&d.available&&!await ask('用本机模型重新翻译','将按当前选项处理整份 PDF。原件和手工校订会保留，新版通过检查后会更新输出。','开始本机翻译'))return;
    if(action==='export'&&!await ask('导出修订版','将把已保存的校订应用到整份 PDF。新版通过检查后，会替换输出目录里的上一版。英文原件会保留。','开始导出'))return;
    state.busy=true;
    try{
        await api(endpoint(d.id,'run'),options);state.config=null;state.plan=null;await fetchLibrary();go('task',d.id);
    }finally{state.busy=false}
}
async function quit(){
    if(state.active)return modal('还有任务正在进行','<p>退出前请先暂停正在处理的文档，以便保存进度。</p>',btn('close','','取消')+btn('active','clock','查看任务','primary'));
    if(!await allowLeave()||!await ask('退出印页','退出后将关闭本机服务。已保存的校订和进度会保留。','退出印页'))return;
    state.stopped=true;
    try{await api('/api/quit',{})}catch(e){state.stopped=false;throw e}
    document.body.classList.remove('isreading');$('.top').hidden=true;
    main.innerHTML=`<div class="wrap"><div class="panel empty">${ic('check')}<h2>印页已退出</h2><p class="subtle">可以关闭此标签页。下次双击“印页.exe”即可重新打开。</p></div></div>`;
}
async function action(el){
    const act=el.dataset.do,s=state.book, id=el.closest('[data-id]')?.dataset.id||state.id,d=docById(id);
    if(el.disabled||state.stopped)return;
    switch(act){
        case 'close':dialog.close('cancel');break;
        case 'confirm':dialog.close('ok');break;
        case 'env':await environment();break;
        case 'report':await api('/api/report',{});break;
        case 'config':
            state.config=d.id;state.mode=d.mode||'small';state.provider=d.provider||'offline';
            renderTask(d);break;
        case 'cancel-config':state.config=null;renderTask(d);break;
        case 'provider':
            state.provider=el.dataset.mode;
            if(state.view==='home')renderHome();else renderTask(d);
            $('[data-do=provider][data-mode="'+state.provider+'"]')?.focus({preventScroll:true});break;
        case 'prepare-colab':await run(d,act);break;
        case 'confirm-cloud':await run(d,'confirm-colab');break;
        case 'cloud-prev':case 'cloud-next':
            state.plan.part+=act==='cloud-prev'?-1:1;showCloudText();
            $('#cloud-list').scrollTop=0;break;
        case 'restore':
            await api(endpoint(d.id,'restore'),{});await fetchLibrary();state.plan=null;go('task',d.id);break;
        case 'quit':await quit();break;
        case 'pick':input.value='';input.click();break;
        case 'home':case 'library':go(act);break;
        case 'task':case 'source':case 'read':go(act,id);break;
        case 'active':dialog.close();go('task',state.active);break;
        case 'back':go(s.from,s.from==='task'?d.id:null);break;
        case 'unfilter':state.filter='all';state.query='';renderLibrary();break;
        case 'mode':
            state.mode=el.dataset.mode;
            if(state.view==='task'&&state.provider==='colab'){
                renderTask(d);$('[data-do=mode][data-mode="'+state.mode+'"]')?.focus({preventScroll:true});break;
            }
            $$('[data-do=mode]').forEach(e=>{e.classList.toggle('chosen',e===el);e.setAttribute('aria-pressed',String(e===el))});
            $('.modehint').textContent=modeText();break;
        case 'resume':case 'start':case 'export':await run(d,act);break;
        case 'pause':
            await api(endpoint(id,'pause'),{});state.paused=id;renderTask(d);break;
        case 'folder':await api(endpoint(id,'folder'),{});break;
        case 'find':
            if(s&&await allowLeave()){
                if(s.drawer==='find')drawer('','','');else openFind();
            }
            break;
        case 'find-prev':case 'find-next':lookup(Math.max(0,s.queryBook.part+(act==='find-next'?1:-1)));break;
        case 'find-show':case 'find-edit':await showMatch(Number(el.dataset.i),act==='find-edit');break;
        case 'reading':{
            const link=s&&s.drawer!=='edit'&&readingTargets(d,s).find(l=>l.tag===Number(el.dataset.tag));
            if(link)await changePage(link.target,link.target_tag);
            break;
        }
        case 'prev':case 'next':case 'jump':
            await changePage(act==='jump'?el.dataset.page:s.page+(act==='prev'?-1:1));break;
        case 'rail':setRail(!s.rail);break;
        case 'sync':
            s.sync=!s.sync;el.classList.toggle('active',s.sync);el.setAttribute('aria-pressed',String(s.sync));
            if(s.sync)$('.paperzone').dispatchEvent(new Event('scroll'));
            toast(s.sync?'已同步滚动':'可分别滚动原文和译文');break;
        case 'fit':scalePanes('fit',false);break;
        case 'width':scalePanes(1);break;
        case 'plus':scalePanes(s.zoom*1.25);break;
        case 'minus':scalePanes(s.zoom/1.25);break;
        case 'bookmode':
            if(el.dataset.mode===s.mode||!await allowLeave())break;
            s.mode=el.dataset.mode;
            if(s.mode==='source'&&s.drawer==='edit')drawer('','','');
            s.drawing=false;s.selected=null;
            renderPage(scrollPosition());break;
        case 'closedrawer':case 'edit':case 'audit':
            if(!await allowLeave())break;
            if(act==='closedrawer'||act===s.drawer){s.drawing=false;s.selected=null;drawer('','','');footer()}
            else if(act==='edit')await showEdit();else showAudit();
            break;
        case 'gap':await locateGap(Number(el.dataset.block));break;
        case 'unselect':case 'block':case 'locate':
            if(!await allowLeave())break;
            s.drawing=false;
            await showEdit(act==='unselect'?null:Number(el.dataset.block),act==='locate');break;
        case 'draw':
            s.drawing=!s.drawing;await showEdit();
            if(s.drawing&&innerWidth<=860){$('.drawer').hidden=true;toast('拖动鼠标框选文字，按 Esc 可取消。')}
            break;
        case 'align':
            $$('[data-align]').forEach(e=>{e.classList.toggle('chosen',e===el);e.setAttribute('aria-pressed',String(e===el))});s.touched=true;break;
        case 'suggest':case 'recognize':await suggestTranslation(act==='recognize');break;
        case 'accept':
            if(!s.proposal)break;
            $('#translation').value=s.proposal;$('#translation').disabled=false;
            if($('#retain'))$('#retain').checked=false;
            $('#textlength').textContent=s.proposal.length+' 字';s.touched=true;
            $('.suggest').open=false;$('#translation').focus();break;
        case 'save':case 'reset':await saveEdit(act==='reset');break;
    }
}
document.addEventListener('click',e=>{
    const el=e.target.closest?.('[data-do]');
    if(el)action(el).catch(fail)
});
document.addEventListener('pointerdown',drawHandler);
input.onchange=()=>fileIn(input.files[0]).catch(fail);
for(const event of ['dragenter','dragover','dragleave','drop']){
    document.addEventListener(event,e=>{
        if(!e.dataTransfer?.types.includes('Files'))return;
        e.preventDefault();document.body.classList.toggle('dragover',event==='dragenter'||event==='dragover');
        if(event!=='drop'||dialog.open||state.stopped)return;
        if(e.dataTransfer.files.length!==1)return toast('请一次拖入一份 PDF。',true);
        fileIn(e.dataTransfer.files[0]).catch(fail);
    })
}
document.addEventListener('input',e=>{
    const el=e.target,id=el.id;
    if(id==='query'){state.query=el.value;filterLibrary()}
    if(id==='filter'){state.filter=el.value;filterLibrary()}
    if(id==='enhance')state.enhance=el.checked;
    if(id==='cloud-search'||id==='cloud-page')showCloudText(true);
    if(id==='cloud-limit'||id==='cloud-ok')updateCloudCost();
    if(!state.book)return;
    if((id==='book-query'||id==='book-scope')&&!e.isComposing)lookup(0,id==='book-query'?260:0);
    if(['translation','scale','retain','transcript','fontface'].includes(id))state.book.touched=true;
    if(id==='transcript'&&$('#suggestion')){$('#suggestion').replaceChildren();state.book.proposal=''}
    if(id==='translation')$('#textlength').textContent=el.value.length+' 字';
    if(id==='scale')$('#scalenum').textContent=el.value+'%';
    if(id==='retain')$('#translation').disabled=el.checked;
});
document.addEventListener('change',e=>{
    if(e.target.id==='pageno')changePage(e.target.value).catch(fail);
    if(e.target.id==='reference-edition')switchReference(e.target.value);
});
document.addEventListener('keydown',e=>{
    if(dialog.open||e.isComposing)return;
    if(e.target.id==='book-query'&&e.key==='Enter'){e.preventDefault();lookup();return}
    if((e.ctrlKey||e.metaKey)&&!e.altKey&&e.key.toLowerCase()==='f'&&state.book&&$('#find-button')&&!/textarea/i.test(e.target.tagName)){
        e.preventDefault();
        if(state.book.drawer==='find'){$('#book-query').focus();$('#book-query').select()}
        else $('#find-button').click();
        return;
    }
    if(e.target.id==='book-query'&&e.key==='Escape'&&!e.target.value){$('[data-do=closedrawer]')?.click();return}
    if(e.target.matches('.drop')&&['Enter',' '].includes(e.key)){e.preventDefault();input.click();return}
    if(e.target.id==='pageno'&&e.key==='Enter'){e.target.blur();return}
    if(e.target.id==='translation'&&(e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'){e.preventDefault();saveEdit().catch(fail);return}
    if(!state.book||/input|textarea|select/i.test(e.target.tagName))return;
    if(e.key==='Escape'&&state.book.drawing){state.book.drawing=false;showEdit().catch(fail);return}
    if(e.key==='Escape'&&state.book.drawer){$('[data-do=closedrawer]')?.click();return}
    if(['ArrowLeft','ArrowRight'].includes(e.key)&&!e.altKey&&!e.ctrlKey&&!e.metaKey){
        e.preventDefault();changePage(state.book.page+(e.key==='ArrowLeft'?-1:1)).catch(fail)
    }
});
window.addEventListener('beforeunload',e=>{
    if(state.book?.touched){e.preventDefault();e.returnValue=''}
});
window.addEventListener('hashchange',()=>{if(!state.stopped)route().catch(fail)});
let resizeFrame;
window.addEventListener('resize',()=>{
    cancelAnimationFrame(resizeFrame);
    resizeFrame=requestAnimationFrame(()=>{
        if(!state.book)return;
        scalePanes(state.book.zoom);
        if(state.book.rail) $('.thumbs .here')?.scrollIntoView({block:'nearest'});
    });
});
let refreshing=false;
async function monitor(){
    if(state.stopped||refreshing||document.hidden&&!state.active)return;
    refreshing=true;
    try{await refresh()}catch(e){if(state.active)fail(e)}
    finally{refreshing=false}
}
function initialProvider(env){
    return env?.colab && !(env.engine && env.modelSize) ? 'colab' : 'offline';
}
async function load(){
    await Promise.all([fetchLibrary(),api('/api/environment').then(e=>state.env=e)]);
    state.enhance=Boolean(state.env?.editorSize);
    state.provider=initialProvider(state.env);
    await route();
    setInterval(()=>{if(state.active)monitor()},1250);
    setInterval(()=>{if(!state.active)monitor()},8000);
    document.addEventListener('visibilitychange',()=>{if(!document.hidden)monitor()});
}
load().catch(e=>{
    main.innerHTML=`<div class="wrap"><div class="panel empty"><h2>无法读取文档库</h2><p class="subtle">${esc(e.message)}</p><a class="btn primary" href="/">重新连接</a></div></div>`;
});
