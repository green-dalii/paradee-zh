/* ================= R22 · 左侧「本页目录」（自包含，不依赖页面已有 DOM 结构） =================
   这一段**完全自包含**：只读 document 里已有的 <section class="sec"> 与其中的 <h2>，自己创建 #sidebar、
   自己绑定高亮与点击；**不依赖页面已有的任何 DOM 结构、不依赖框架、不引外部资源**。
   没有 <section class="sec">/没有 <h2> 的页面会静默不注入 —— 注入失败最多等于"这一页没有索引"，
   不影响本文件其余脚本（下面的一切都是页面既有逻辑）。
   1) 收集：document.querySelectorAll('section.sec')，每节取第一个 h2；没有 id 的**就地补一个稳定 id**
      （`sb-<父 section 的 id>`，父节没有 id 就用序号），写回 DOM，**不改任何 html 文件**。
   2) 高亮：IntersectionObserver 观察每个 section，取"视口中带（25%–35% 之间那条带）里最靠上的那一节"。
   3) 点击：preventDefault + scrollIntoView（behavior 尊重 prefers-reduced-motion），
      并用 history.replaceState 更新地址栏 hash（不触发 hashchange，避免和页面既有的"折叠区展开"逻辑打架）。
   4) 侧栏条目标题超过一列宽时由 CSS 省略号截断，完整标题放在 title 属性里。
   窄屏（≤1200px）见 assets/site.css：整列隐藏，页头原有的 .toc chips 仍在。 */
(function(){
  'use strict';
  function build(){
    var secs=document.querySelectorAll('section.sec');
    if(!secs.length)return;
    var items=[],i,h2,a,id,txt;
    for(i=0;i<secs.length;i++){
      h2=secs[i].querySelector('h2');
      if(!h2)continue;
      if(!h2.id){
        id='sb-'+(secs[i].id||('s'+i));
        var n=2;
        while(document.getElementById(id)) id='sb-'+(secs[i].id||('s'+i))+'-'+(n++);
        h2.id=id;
      }
      txt=(h2.textContent||'').replace(/\s+/g,' ').replace(/^\s+|\s+$/g,'');
      if(!txt)continue;
      items.push({sec:secs[i],id:h2.id,txt:txt});
    }
    if(items.length<2)return;                 /* 只有一节时侧栏没意义，也不加 has-sidebar（正文不右移） */
    var aside=document.createElement('aside');
    aside.id='sidebar'; aside.className='sidebar';   /* 用户口径的选择器是 .sidebar；id 只作调试/文档锚点 */
    var hd=document.createElement('div'); hd.className='sb-hd'; hd.textContent='本页目录';
    var nav=document.createElement('nav'); nav.setAttribute('aria-label','本页目录');
    var links=[];
    function setOn(k){ links.forEach(function(x,j){ x.classList.toggle('on',j===k); }); }
    items.forEach(function(it){
      var el=document.createElement('a');
      el.href='#'+it.id; el.textContent=it.txt; el.title=it.txt;
      el.addEventListener('click',function(e){
        e.preventDefault();
        var rm=window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        try{ it.sec.scrollIntoView({behavior:rm?'auto':'smooth',block:'start'}); }
        catch(err){ it.sec.scrollIntoView(); }
        if(window.history&&history.replaceState) history.replaceState(null,'','#'+it.id);
        setOn(links.indexOf(el));
      });
      nav.appendChild(el); links.push(el);
    });
    var ft=document.createElement('div'); ft.className='sb-ft';
    ft.textContent='共 '+items.length+' 节 · 滚动高亮';
    aside.appendChild(hd); aside.appendChild(nav); aside.appendChild(ft);
    document.body.appendChild(aside);
    document.body.classList.add('has-sidebar');

    var vis={}, cur=-1;
    function pick(){
      for(var j=0;j<items.length;j++){
        if(vis[items[j].id]){ if(j!==cur){ cur=j; setOn(j); } return; }
      }
    }
    if(!('IntersectionObserver' in window)){ setOn(0); return; }
    var obs=new IntersectionObserver(function(es){
      es.forEach(function(en){
        for(var j=0;j<items.length;j++){
          if(items[j].sec===en.target){ vis[items[j].id]=en.isIntersecting; break; }
        }
      });
      pick();
    },{rootMargin:'-25% 0px -65% 0px'});
    items.forEach(function(it){ obs.observe(it.sec); });
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',build);
  else build();
})();


(function(){
'use strict';
var $=function(s){return document.querySelector(s)},
    $$=function(s){return Array.prototype.slice.call(document.querySelectorAll(s))};
var DATA=window.DECK_DATA||{runs:[],meta:{}};
var RUNS=DATA.runs||[], META=DATA.meta||{};

/* ---------------- tooltip ---------------- */
var tip=$('#tip');
function moveTip(x,y){
  var w=tip.offsetWidth,h=tip.offsetHeight,l=x+14,t=y+14;
  if(l+w>innerWidth-10){l=x-w-14;} if(t+h>innerHeight-10){t=y-h-14;}
  if(l<8)l=8; if(t<8)t=8;
  tip.style.left=l+'px'; tip.style.top=t+'px';
}
function showTip(html,x,y){ tip.innerHTML=html; tip.classList.add('on'); moveTip(x,y); }
function hideTip(){ tip.classList.remove('on'); }
document.addEventListener('mouseover',function(e){
  var el=e.target.closest&&e.target.closest('[data-tip]');
  if(el) showTip(el.getAttribute('data-tip'),e.clientX,e.clientY);
});
document.addEventListener('mousemove',function(e){
  if(e.target.closest&&e.target.closest('[data-tip]')) moveTip(e.clientX,e.clientY);
  else if(tip.classList.contains('on')&&!(e.target.closest&&e.target.closest('canvas'))) hideTip();
});
document.addEventListener('mouseout',function(e){
  var el=e.target.closest&&e.target.closest('[data-tip]');
  if(el) hideTip();
});
window.addEventListener('scroll',hideTip,{passive:true});

/* ---------------- progress + nav ---------------- */
var pbar=$('#pbar'), ticking=false;
function onScroll(){
  if(ticking)return; ticking=true;
  requestAnimationFrame(function(){
    var h=document.documentElement.scrollHeight-innerHeight;
    pbar.style.width=(h>0?Math.min(100,Math.max(0,(scrollY/h)*100)):0)+'%';
    ticking=false;
  });
}
addEventListener('scroll',onScroll,{passive:true}); onScroll();

var navLinks=$$('#nav a');
var secs=navLinks.map(function(a){return document.querySelector(a.getAttribute('href'));});
var navObs=new IntersectionObserver(function(es){
  es.forEach(function(en){
    if(!en.isIntersecting)return;
    var i=secs.indexOf(en.target); if(i<0)return;
    navLinks.forEach(function(a,j){a.classList.toggle('on',j===i);});
  });
},{rootMargin:'-45% 0px -50% 0px'});
secs.forEach(function(s){ if(s) navObs.observe(s); });

/* ---------------- reveal + countup ---------------- */
var revObs=new IntersectionObserver(function(es){
  es.forEach(function(en){ if(en.isIntersecting){ en.target.classList.add('in'); revObs.unobserve(en.target); } });
},{rootMargin:'0px 0px -8% 0px'});
$$('.reveal').forEach(function(el){revObs.observe(el);});

function fmtCount(v,fmt){
  if(fmt==='comma') return Math.round(v).toLocaleString('en-US');
  if(fmt==='m') return (Math.round(v*1000)/1000).toFixed(3);
  return String(Math.round(v));
}
var cntObs=new IntersectionObserver(function(es){
  es.forEach(function(en){
    if(!en.isIntersecting)return;
    var el=en.target; cntObs.unobserve(el);
    var target=parseFloat(el.getAttribute('data-count')), fmt=el.getAttribute('data-fmt'), t0=null;
    var started=false;
    function tick(ts){
      if(!started){ started=true; t0=ts; requestAnimationFrame(tick); return; }
      var p=Math.min(1,(ts-t0)/950), e=1-Math.pow(1-p,3);
      el.textContent=fmtCount(target*e,fmt);
      if(p<1) requestAnimationFrame(tick); else el.textContent=fmtCount(target,fmt);
    }
    requestAnimationFrame(tick);
    setTimeout(function(){ el.textContent=fmtCount(target,fmt); },1600);
  });
},{rootMargin:'0px 0px -10% 0px'});
$$('[data-count]').forEach(function(el){cntObs.observe(el);});
addEventListener('beforeprint',function(){
  $$('[data-count]').forEach(function(el){
    var t=parseFloat(el.getAttribute('data-count')); if(isFinite(t)) el.textContent=fmtCount(t,el.getAttribute('data-fmt'));
  });
});

/* ---------------- stamps ---------------- */
$$('#navstamp,#footstamp').forEach(function(el){ el.textContent=META.built||'—'; });
/* 在飞 run 的实时提示：优先 status==="running" 的 run（今天 = v7），
   没有在飞的就提示最近完成的那个。元素可以是 #livenote 或历史的 #v3note。 */
(function(){
  var el=$('#livenote')||$('#v3note'); if(!el)return;
  var live=RUNS.filter(function(r){return r.status==='running';})[0]||RUNS[RUNS.length-1];
  el.innerHTML = live
    ? '训练看板里可以看这条 run 的实时曲线：<b>'+(live.short||live.label)+'</b> 已解析到 <b>step '+live.last_step+'</b>（日志最后写入 '+live.updated+'，状态：'+(live.status==='running'?'训练中':'已完成')+'）。'
    : '训练看板里可以看这条 run 的实时曲线。';

/* ---------------- R18：折叠附录里的锚点自动展开 ----------------
   时间流水搬进 <details> 后，外部链接 #round14 之类要能落到内容上。 */
(function(){
  function openHash(){
    var h=location.hash.slice(1); if(!h) return;
    var el=document.getElementById(h); if(!el) return;
    var d=el.closest?el.closest('details'):null;
    if(d){ d.open=true; setTimeout(function(){ el.scrollIntoView({block:'start'}); },30); }
  }
  addEventListener('hashchange',openHash);
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',openHash); else openHash();
})();
})();

/* ---------------- dashboard（六张联动小图 · 每指标一行独立缩放） ---------------- */
var METRICS=[
  {k:'loss',label:'loss',c:'#2f5d80'},
  {k:'mel',label:'mel',c:'#a2742c'},
  {k:'stft',label:'stft',c:'#6e4e63'},
  {k:'adv',label:'adv',c:'#4a6b52'},
  {k:'fm',label:'fm',c:'#a34a3a'},
  {k:'d',label:'d',c:'#5f7f9c'},
  {k:'harm',label:'harm',c:'#8a7a2f'},
  {k:'mod',label:'mod',c:'#8a6f84'},
  {k:'flat',label:'flat',c:'#979186'},
  {k:'lr',label:'lr',c:'#514c42'},
  {k:'dur',label:'dur',c:'#5c6b45'},
  {k:'f0',label:'f0',c:'#b0612f'},
  {k:'n',label:'n',c:'#4a6b7a'},
  {k:'asr',label:'asr',c:'#7a5b6e'}
];
var MCOL={}; METRICS.forEach(function(m){ MCOL[m.k]=m; });
var DASHES=[[],[6,4],[2,3],[10,4]];
var PANELS=[
  {id:'spec',rows:['loss','mel','stft'],log:true,hint:'换一个解码器 run 试试（v1.0 stage1 / v1.1 GAN / G1 延长）'},
  {id:'adv', rows:['adv','fm','d'],hint:'只有 GAN 阶段的 run 有 adv / fm / d（v1.1 GAN / G1 延长 / P-R0）'},
  {id:'reg', rows:['harm','mod','flat'],hint:'harm/mod 在 stage1 与 GAN 阶段都有；flat 只在 flat 探针 run 里'},
  {id:'lr',  rows:['lr'],expo:true,hint:'lr 只在 v1.1 stage1 / v1.1 GAN / P-R0 里——点上面的「P-R0」看余弦尾巴'},
  {id:'text',rows:['dur','f0','n','asr'],hint:'只有文本端 run 有这四项 —— 点上面的「v7 叠加（训练中）」或「v1.1 文本端」'},
  {id:'eval',rows:[],eval:true,hint:'当前 run 没写 EVAL 行（v7 还在跑，2000 步结束才有）'}
];
var D={runs:{},log:false,ev:true};
var HOV=null;
function sel(){ return RUNS.filter(function(r){return D.runs[r.id];}); }
function fmt(v){
  if(v===null||v===undefined)return '—';
  var a=Math.abs(v);
  if(a!==0&&a<0.001) return v.toExponential(2);
  if(a>=1000) return v.toFixed(0);
  if(a>=100) return v.toFixed(1);
  if(a>=1) return v.toFixed(3);
  if(a>=0.01) return v.toFixed(4);
  return v.toPrecision(4);
}
function xDom(rs){
  var a=Infinity,b=-Infinity;
  rs.forEach(function(r){ r.steps.forEach(function(v){ if(v<a)a=v; if(v>b)b=v; }); });
  if(!isFinite(a))return null;
  if(a===b)b=a+1;
  return [a,b];
}
function buildChips(){
  var rb=$('#runbar'); if(!rb)return; rb.innerHTML='';
  RUNS.forEach(function(r){
    var b=document.createElement('button'); b.type='button';
    b.className='chip run'+(D.runs[r.id]?' on':'');
    b.textContent=r.short||r.label; b.title=r.log||'';
    b.addEventListener('click',function(){
      if(D.runs[r.id]){ if(Object.keys(D.runs).length>1) delete D.runs[r.id]; }
      else D.runs[r.id]=true;
      syncChips(); drawAll();
    });
    rb.appendChild(b);
  });
}
function syncChips(){
  $$('#runbar .chip').forEach(function(b,i){ var r=RUNS[i]; if(r) b.classList.toggle('on',!!D.runs[r.id]); });
  if($('#btnLog')) $('#btnLog').classList.toggle('on',D.log);
  if($('#btnEval')) $('#btnEval').classList.toggle('on',D.ev);
}
function drawPanel(p){
  var cv=document.getElementById('g-'+p.id); if(!cv)return null;
  var rs=sel(); var xd=xDom(rs);
  var rows=p.eval?['__eval']:p.rows;
  var W=cv.clientWidth||420;
  var dpr=Math.min(2,window.devicePixelRatio||1);
  if(p.eval && !D.ev){
    var Hh=64; cv.style.height=Hh+'px';
    cv.width=Math.round(W*dpr); cv.height=Math.round(Hh*dpr);
    var ch=cv.getContext('2d'); ch.setTransform(dpr,0,0,dpr,0,0); ch.clearRect(0,0,W,Hh);
    ch.fillStyle='#b6b0a2'; ch.font='11px sans-serif'; ch.textAlign='center';
    ch.fillText('已隐藏 EVAL 点（点上方「显示 EVAL 点」打开）',W/2,34);
    return null;
  }
  var anyData = xd && rows.some(function(k){
    if(k==='__eval') return rs.some(function(r){ return (r.eval||[]).length>0; });
    return rs.some(function(r){ var a=r.series[k]; return a && a.some(function(v){return v!==null&&v!==undefined;}); });
  });
  if(!anyData){
    var H0=64; cv.style.height=H0+'px';
    cv.width=Math.round(W*dpr); cv.height=Math.round(H0*dpr);
    var c0=cv.getContext('2d'); c0.setTransform(dpr,0,0,dpr,0,0); c0.clearRect(0,0,W,H0);
    c0.fillStyle='#b6b0a2'; c0.font='11px sans-serif'; c0.textAlign='center';
    c0.fillText('当前 run 无此指标',W/2,26);
    c0.fillStyle='#a9a496'; c0.font='10.5px sans-serif';
    c0.fillText(p.hint||'',W/2,46);
    return null;
  }
  var rowH=34,T=2,B=13,H=T+rows.length*rowH+B;
  cv.style.height=H+'px';
  cv.width=Math.round(W*dpr); cv.height=Math.round(H*dpr);
  var ctx=cv.getContext('2d'); ctx.setTransform(dpr,0,0,dpr,0,0); ctx.clearRect(0,0,W,H);
  ctx.font='10px ui-monospace,Menlo,monospace';
  var L=58,R=108,w=W-L-R,xmin=xd[0],xmax=xd[1];
  var xp=function(v){ return L+((v-xmin)/(xmax-xmin))*w; };
  var geo={L:L,w:w,T:T,rowH:rowH,xmin:xmin,xmax:xmax,xp:xp,p:p,rows:[]};
  var measured=false;
  rows.forEach(function(k,ri){
    var y0=T+ri*rowH, yTop=y0+4, yBot=y0+25;
    var isEval=(k==='__eval');
    var m=isEval?null:MCOL[k];
    var color=isEval?'#2f5d80':m.c;
    var series=[], vmin=Infinity, vmax=-Infinity;
    rs.forEach(function(r){
      if(isEval){
        var ev=(r.eval||[]).map(function(e){ return {x:e.s,y:e.d}; });
        ev.forEach(function(q){ if(q.y<vmin)vmin=q.y; if(q.y>vmax)vmax=q.y; });
        if(ev.length) series.push({r:r,pts:ev,dash:false});
      } else {
        var arr=r.series[k]; if(!arr)return;
        var pts=[];
        for(var j=0;j<arr.length;j++){
          var v=arr[j]; if(v===null||v===undefined)continue;
          pts.push({x:r.steps[j],y:v});
          if(v<vmin)vmin=v; if(v>vmax)vmax=v;
        }
        if(pts.length) series.push({r:r,pts:pts});
      }
    });
    /* label */
    ctx.textAlign='left'; ctx.font='10.5px ui-monospace,Menlo,monospace';
    ctx.fillStyle='#8c877b'; ctx.fillText(k==='__eval'?'dtw_l1':k, 4, y0+16);
    if(!series.length||!isFinite(vmin)){
      ctx.fillStyle='#cfc8b8'; ctx.fillText('—', L+4, y0+16);
      geo.rows.push({k:k,has:false});
      return;
    }
    measured=true;
    var LOG=(D.log&&p.log&&vmin>0);
    var lo=LOG?Math.log10(vmin):vmin, hi=LOG?Math.log10(vmax):vmax;
    if(hi-lo<1e-12){ hi+=0.5; lo-=0.5; }
    var pad=(hi-lo)*0.15; lo-=pad; hi+=pad;
    var yp=function(v){ var t=LOG?Math.log10(v):v; return yBot-((t-lo)/(hi-lo))*(yBot-yTop); };
    /* baseline + separator */
    ctx.strokeStyle='#efe9dc'; ctx.lineWidth=1;
    ctx.beginPath(); ctx.moveTo(L,yBot); ctx.lineTo(L+w,yBot); ctx.stroke();
    /* lines */
    series.forEach(function(s,si){
      ctx.setLineDash(series.length>1?DASHES[si%DASHES.length]:[]);
      if(isEval){
        s.pts.forEach(function(q){
          var px=xp(q.x),py=yp(q.y);
          ctx.beginPath(); ctx.arc(px,py,2.6,0,6.2832);
          ctx.fillStyle='#fffdf8'; ctx.fill();
          ctx.strokeStyle=color; ctx.lineWidth=1.3; ctx.stroke();
        });
      } else {
        ctx.strokeStyle=color; ctx.lineWidth=1.5; ctx.beginPath();
        var started=false;
        s.pts.forEach(function(q){
          var px=xp(q.x),py=yp(q.y);
          if(!started){ ctx.moveTo(px,py); started=true; } else ctx.lineTo(px,py);
        });
        ctx.stroke();
      }
    });
    ctx.setLineDash([]);
    /* right readout */
    var first=series[0].pts[0].y, last=series[0].pts[series[0].pts.length-1].y;
    ctx.textAlign='right'; ctx.fillStyle='#b6b0a2'; ctx.font='9.5px ui-monospace,Menlo,monospace';
    var txt = fmt(first)+' → '+fmt(last);
    ctx.fillText(txt, W-4, y0+12);
    geo.rows.push({k:k,has:true,series:series,yp:yp,LOG:LOG});
  });
  /* x labels */
  ctx.textAlign='left'; ctx.fillStyle='#b6b0a2'; ctx.font='9.5px ui-monospace,Menlo,monospace';
  ctx.fillText('step '+Math.round(xmin), L, H-2);
  ctx.textAlign='right';
  ctx.fillText(String(Math.round(xmax)), L+w, H-2);
  /* crosshair */
  if(HOV!==null){
    var xx=xp(HOV);
    if(xx>=L-1&&xx<=L+w+1){
      ctx.strokeStyle='#b9b2a2'; ctx.setLineDash([2,3]); ctx.lineWidth=1;
      ctx.beginPath(); ctx.moveTo(xx,T); ctx.lineTo(xx,T+rows.length*rowH-2); ctx.stroke(); ctx.setLineDash([]);
    }
  }
  return geo;
}
function drawAll(){
  PANELS.forEach(function(p){ p.geo=drawPanel(p); });
  var all=PANELS.some(function(p){ return p.geo && p.geo.rows.some(function(r){return r.has;}); });
  if(!all){ $$('.panel .pfoot').forEach(function(el){ el.textContent='当前 run 无这些指标'; }); }
  else { $$('.panel .pfoot').forEach(function(el){ el.textContent=''; }); }
}
function hoverRows(p,step){
  var html='';
  var rows=(p.eval?['__eval']:p.rows);
  sel().forEach(function(r){
    var bi=0;
    for(var j=0;j<r.steps.length;j++){ if(Math.abs(r.steps[j]-step)<Math.abs(r.steps[bi]-step)) bi=j; }
    var st=r.steps[bi], bits=[];
    rows.forEach(function(k){
      if(k==='__eval'){
        var ev=(r.eval||[]).filter(function(x){return x.s===st;})[0];
        if(ev) bits.push('<span style="color:#2f5d80">dtw_l1</span> '+ev.d.toFixed(4));
        return;
      }
      var arr=r.series[k]; if(!arr||arr[bi]===null||arr[bi]===undefined)return;
      bits.push('<span style="color:'+(MCOL[k]?MCOL[k].c:'#55524a')+'">'+k+'</span> '+fmt(arr[bi]));
    });
    html+='<div style="margin-top:3px"><b>'+(r.short||r.label)+'</b> <span class="k">step '+st+'</span><br>'+(bits.join(' · ')||'<span class="k">该 step 无读数</span>')+'</div>';
  });
  return html;
}
PANELS.forEach(function(p){
  var cv=document.getElementById('g-'+p.id); if(!cv)return;
  cv.addEventListener('mousemove',function(e){
    if(!p.geo)return;
    var b=cv.getBoundingClientRect(), mx=e.clientX-b.left, my=e.clientY-b.top;
    if(mx<p.geo.L||mx>p.geo.L+p.geo.w||my<0||my>p.geo.T+p.geo.rows.length*p.geo.rowH){ HOV=null; drawAll(); hideTip(); return; }
    var v=p.geo.xmin+((mx-p.geo.L)/p.geo.w)*(p.geo.xmax-p.geo.xmin);
    var r=sel()[0]; if(!r)return;
    var near=r.steps[0], nd=1e9;
    r.steps.forEach(function(st){ if(Math.abs(st-v)<nd){nd=Math.abs(st-v);near=st;} });
    HOV=near; drawAll();
    showTip('<b>step '+near+'</b>'+hoverRows(p,near), e.clientX, e.clientY);
  });
  cv.addEventListener('mouseleave',function(){ HOV=null; drawAll(); hideTip(); });
});
if($('#btnAll'))$('#btnAll').addEventListener('click',function(){ RUNS.forEach(function(r){D.runs[r.id]=true;}); syncChips(); drawAll(); });
if($('#btnOne'))$('#btnOne').addEventListener('click',function(){
  var keep=Object.keys(D.runs)[0]||(RUNS[0]&&RUNS[0].id);
  D.runs={}; if(keep)D.runs[keep]=true; syncChips(); drawAll();
});
if($('#btnLog'))$('#btnLog').addEventListener('click',function(){ D.log=!D.log; syncChips(); drawAll(); });
if($('#btnEval'))$('#btnEval').addEventListener('click',function(){ D.ev=!D.ev; syncChips(); drawAll(); });
(function(){
  /* 默认选中 stage2（v1.1 GAN）：它是唯一把六张图都填满的 run，首屏不会出现半屏"无此指标"。
     在飞的 run（如今天的 v7，文本端）只在 runbar 里点开——它的 chip 名字里就写着「训练中」。 */
  var def=RUNS.filter(function(r){return r.id==='stage2';})[0]||RUNS[0];
  if(def) D.runs[def.id]=true;
})();
function buildSummary(){
  var tb=$('#sumtable')&&$('#sumtable').querySelector('tbody'); if(!tb)return;
  tb.innerHTML='';
  RUNS.forEach(function(r){
    var tr=document.createElement('tr');
    var last=r.steps.length?r.steps[r.steps.length-1]:'—';
    var key=[];
    ['loss','mel','stft','adv','d'].forEach(function(k){
      var a=r.series[k]; if(!a)return; var v=a[a.length-1];
      if(v!==null&&v!==undefined) key.push(k+' '+fmt(v));
    });
    if(!key.length&&r.series.dur){ var a2=r.series.dur; key.push('dur '+fmt(a2[a2.length-1])); }
    var status=r.status==='running' ? '<span class="tag run">训练中</span>'
              : (r.status==='queued' ? '<span class="tag grey">排队</span>'
              : (r.status==='nodata' ? '<span class="tag grey">无数据</span>' : '<span class="tag ok">完成</span>'));
    var logp=(r.log||'').split(' + ').map(function(x){ return x.replace(/^\.tmp\//,''); }).join(' + ');
    tr.innerHTML='<td><b>'+(r.short||r.label)+'</b></td><td class="n">'+r.steps[0]+' → '+last+'</td><td class="n">'+r.steps.length+'</td>'
      +'<td class="n">'+(key.join(' · ')||'—')+'</td><td class="n">'+(r.has_lr?'✓':'—')+'</td>'
      +'<td class="n" style="font-size:11.5px;color:#8ba0bf;white-space:normal">'+logp+'<br><span style="color:#a9a496">'+r.updated+'</span></td>'
      +'<td>'+status+'</td>';
    tb.appendChild(tr);
  });
  if($('#snapnote')){
    $('#snapnote').innerHTML='数据快照 <b>'+(META.built||'—')+'</b>：'+RUNS.length+' 个 run、共 '+META.points+' 个 step 点（每 run 已下采样到 ≤1200 点）。'
      +' 训练中 run 的读数是<b>解析时刻</b>的快照，不会自动刷新。';
  }
}

/* ---------------- mini charts ---------------- */
function runById(id){ return RUNS.filter(function(r){return r.id===id;})[0]; }
function spark(cv,series,opt){
  if(!cv||!series.length)return;
  var cssW=cv.clientWidth||380, cssH=cv.clientHeight||120;
  var dpr=Math.min(2,window.devicePixelRatio||1);
  cv.width=Math.round(cssW*dpr); cv.height=Math.round(cssH*dpr);
  var ctx=cv.getContext('2d'); ctx.setTransform(dpr,0,0,dpr,0,0); ctx.clearRect(0,0,cssW,cssH);
  var L=4,R=6,T=8,B=16, w=cssW-L-R, h=cssH-T-B;
  var xmin=Infinity,xmax=-Infinity,ymin=Infinity,ymax=-Infinity;
  series.forEach(function(s){ s.xs.forEach(function(x,i){ if(x<xmin)xmin=x; if(x>xmax)xmax=x;
      var v=s.ys[i]; if(v===null||v===undefined)return; if(v<ymin)ymin=v; if(v>ymax)ymax=v; }); });
  if(!isFinite(xmin))return;
  var pad=(ymax-ymin)*0.12||0.1; ymin-=pad; ymax+=pad;
  var xp=function(v){return L+((v-xmin)/((xmax-xmin)||1))*w;};
  var yp=function(v){return T+h-((v-ymin)/((ymax-ymin)||1))*h;};
  ctx.strokeStyle='#e9e3d5'; ctx.lineWidth=1;
  for(var i=0;i<=2;i++){ var yy=T+(i/2)*h; ctx.beginPath(); ctx.moveTo(L,yy); ctx.lineTo(L+w,yy); ctx.stroke(); }
  series.forEach(function(s){
    ctx.strokeStyle=s.c; ctx.lineWidth=1.8; ctx.beginPath();
    var started=false;
    for(var j=0;j<s.xs.length;j++){ var v=s.ys[j]; if(v===null||v===undefined){started=false;continue;}
      var px=xp(s.xs[j]),py=yp(v); if(!started){ctx.moveTo(px,py);started=true;} else ctx.lineTo(px,py); }
    ctx.stroke();
    ctx.lineTo(xp(s.xs[s.xs.length-1]),T+h); ctx.lineTo(xp(s.xs[0]),T+h); ctx.closePath();
    ctx.globalAlpha=0.08; ctx.fillStyle=s.c; ctx.fill(); ctx.globalAlpha=1;
  });
  cv._geo={L:L,T:T,w:w,h:h,xmin:xmin,xmax:xmax,xp:xp,yp:yp,series:series};
}
function bindMini(cv){
  if(!cv)return;
  cv.addEventListener('mousemove',function(e){
    var g=cv._geo; if(!g)return;
    var b=cv.getBoundingClientRect(), mx=e.clientX-b.left;
    if(mx<g.L||mx>g.L+g.w){hideTip();return;}
    var sv=g.xmin+((mx-g.L)/g.w)*(g.xmax-g.xmin);
    var html='', near=null, nd=1e9;
    g.series.forEach(function(s){
      var bi=0; for(var j=0;j<s.xs.length;j++){ if(Math.abs(s.xs[j]-sv)<Math.abs(s.xs[bi]-sv)) bi=j; }
      var x=s.xs[bi]; if(Math.abs(x-sv)<nd){nd=Math.abs(x-sv);near=x;}
      var v=s.ys[bi];
      html+='<div><span style="color:'+s.c+'">'+s.label+'</span> '+fmt(v)+'</div>';
    });
    showTip('<b>step '+near+'</b>'+html,e.clientX,e.clientY);
  });
  cv.addEventListener('mouseleave',hideTip);
}
function setNum(id,txt){ var el=document.getElementById(id); if(el)el.innerHTML=txt; }
function drawMinis(){
  var r1=runById('stage1');
  var cv1=document.getElementById('mini1');
  if(r1&&cv1){
    spark(cv1,[{xs:r1.steps,ys:r1.series.mel,c:'#a2742c',label:'mel'},
               {xs:r1.steps,ys:r1.series.stft,c:'#6e4e63',label:'stft'}]);
    setNum('m1num','mel '+fmt(r1.series.mel[0])+' → <b>'+fmt(r1.series.mel[r1.series.mel.length-1])+'</b> · stft '+fmt(r1.series.stft[0])+' → '+fmt(r1.series.stft[r1.series.stft.length-1]));
  } else if(cv1){ cv1.parentNode.querySelector('.cap').insertAdjacentHTML('beforebegin','<div class="mnum">无数据</div>'); }
  var r2=runById('stage2'), cv2=document.getElementById('mini2');
  if(r2&&cv2){
    spark(cv2,[{xs:r2.steps,ys:r2.series.adv,c:'#4a6b52',label:'adv'},
               {xs:r2.steps,ys:r2.series.d,c:'#5f7f9c',label:'d'}]);
    setNum('m2num','adv '+Math.min.apply(null,r2.series.adv).toFixed(2)+'–'+Math.max.apply(null,r2.series.adv).toFixed(2)
      +' · d '+Math.min.apply(null,r2.series.d).toFixed(2)+'–'+Math.max.apply(null,r2.series.d).toFixed(2));
  }
  var r3=runById('pr0'), cv3=document.getElementById('mini3');
  if(r3&&cv3&&r3.series.lr){
    spark(cv3,[{xs:r3.steps,ys:r3.series.lr,c:'#514c42',label:'lr'}]);
    var lr=r3.series.lr, firstLr=lr[0];
    setNum('m3num','lr 首值 '+firstLr.toExponential(2)+' → 末值 '+lr[lr.length-1].toExponential(2)+'（'+r3.steps[0]+' → '+r3.steps[r3.steps.length-1]+'）');
  }
  var r4=runById('m3'), cv4=document.getElementById('mini4');
  if(r4&&cv4){
    spark(cv4,[{xs:r4.steps,ys:r4.series.loss,c:'#2f5d80',label:'loss'},
               {xs:r4.steps,ys:r4.series.dur,c:'#5c6b45',label:'dur'}]);
    setNum('m4num','loss '+fmt(r4.series.loss[0])+' → <b>'+fmt(r4.series.loss[r4.series.loss.length-1])+'</b> · dur '+fmt(r4.series.dur[0])+' → '+fmt(r4.series.dur[r4.series.dur.length-1]));
  }
  $$('.mchart').forEach(bindMini);
}

/* ---------------- boot ---------------- */
function boot(){
  if(!document.getElementById('runbar')) return;
  buildChips(); syncChips(); drawAll(); buildSummary(); drawMinis();
}
var rz=null;
addEventListener('resize',function(){
  clearTimeout(rz);
  rz=setTimeout(function(){ drawAll(); drawMinis(); },120);
});
if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',boot);
else boot();

/* ---------------- R18：折叠附录里的锚点自动展开 ----------------
   时间流水搬进 <details> 后，外部链接 #round14 之类要能落到内容上。 */
(function(){
  function openHash(){
    var h=location.hash.slice(1); if(!h) return;
    var el=document.getElementById(h); if(!el) return;
    var d=el.closest?el.closest('details'):null;
    if(d){ d.open=true; setTimeout(function(){ el.scrollIntoView({block:'start'}); },30); }
  }
  addEventListener('hashchange',openHash);
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',openHash); else openHash();
})();
})();
