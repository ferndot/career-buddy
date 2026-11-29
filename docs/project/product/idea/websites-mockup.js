(function(){
  var b=document.body, S={screen:'editor',device:'desktop',tab:'ai',page:'about'};
  var T={dirty:0,conflict:0,empty:0};
  var W={desktop:null,tablet:768,mobile:375};
  var NAMES={index:'index.html',about:'about.html',contact:'contact.html',pricing:'pricing.html'};
  function fit(){
    var f=document.querySelector('.frame'),z=document.getElementById('zoomer'),sc=document.getElementById('scroll');
    var w=W[S.device],k=1;
    if(w){k=Math.min(1,(sc.clientWidth-48)/w);}
    z.style.zoom=k; // shortcut: CSS zoom (all current browsers); GrapesJS itself resizes the iframe, no scaling
    var lab=document.getElementById('wlabel'),rd=document.getElementById('wread');
    var nm={desktop:'Desktop',tablet:'Tablet',mobile:'Mobile'}[S.device];
    lab.textContent='GrapesJS canvas · '+nm+(w?' · '+w+'px'+(k<1?' (shown at '+Math.round(k*100)+'%)':''):' · fills width');
    rd.textContent=w?w+'px':'Fills width';
  }
  function sync(){
    ['screen','device','tab','page'].forEach(function(k){b.setAttribute('data-'+k,S[k]);});
    ['dirty','conflict','empty'].forEach(function(k){b.setAttribute('data-'+k,T[k]);});
    document.querySelectorAll('[data-k]').forEach(function(e){var k=e.dataset.k;
      var on=S[k]===e.dataset.v; if(k==='page'&&e.closest('#ctl')) on=S.page==='pricing';
      if(e.tagName==='BUTTON'){e.setAttribute(e.getAttribute('role')==='tab'?'aria-selected':'aria-pressed',on);}});
    document.querySelectorAll('[data-t]').forEach(function(e){if(e.closest('#ctl'))e.setAttribute('aria-pressed',!!T[e.dataset.t]);});
    document.querySelectorAll('.prow').forEach(function(r){r.classList.toggle('on',r.dataset.p===S.page&&!T.empty);});
    var n=NAMES[S.page];
    document.getElementById('ptitle').textContent=T.empty?'No page selected':n;
    document.getElementById('ctxname').textContent=T.empty?'nothing yet':n;
    document.getElementById('aihint').style.display=T.empty?'block':'none';
    document.getElementById('msg').placeholder=T.empty?'Describe the site you want':'Ask for a change to this page';
    var hid=S.page==='pricing', v=document.getElementById('vis'); v.setAttribute('aria-checked',!hid);
    fit();
  }
  document.addEventListener('click',function(e){
    var el=e.target.closest('[data-k],[data-t],[data-theme-set],.pick,.eye,.sw,#btn-exp,.menu button');
    var menu=document.getElementById('menu'),ex=document.getElementById('btn-exp');
    if(!el||!(el===ex||el.closest('.menu'))){menu.classList.remove('open');ex.setAttribute('aria-expanded','false');}
    if(!el)return;
    if(el.dataset&&el.dataset.k){e.preventDefault();
      if(el.dataset.k==='page'&&el.closest('#ctl')&&S.page==='pricing'){S.page='about';}else{S[el.dataset.k]=el.dataset.v;}
      if(el.dataset.k==='page'||el.dataset.k==='screen'&&el.closest('#ctl')&&el.dataset.v==='editor'){}
      if(el.dataset.k==='page'&&S.screen==='list')S.screen='editor';
    }
    else if(el.dataset&&el.dataset.t){var k=el.dataset.t;T[k]=T[k]?0:1; if(k==='dirty'&&el.closest('.savefirst'))T.dirty=0;}
    else if(el.dataset&&el.dataset.themeSet){var t=el.dataset.themeSet;if(t==='auto')document.documentElement.removeAttribute('data-theme');else document.documentElement.setAttribute('data-theme',t);}
    else if(el.classList.contains('pick')){S.page=el.closest('.prow').dataset.p;}
    else if(el.classList.contains('eye')){var r=el.closest('.prow');r.classList.toggle('hidden');el.setAttribute('aria-label',(r.classList.contains('hidden')?'Show ':'Hide ')+NAMES[r.dataset.p]);}
    else if(el.classList.contains('sw')){el.setAttribute('aria-checked',el.getAttribute('aria-checked')!=='true');}
    else if(el===ex){var o=menu.classList.toggle('open');ex.setAttribute('aria-expanded',o);return;}
    sync();
  });
  document.getElementById('btn-save').addEventListener('click',function(){if(T.dirty){T.dirty=0;sync();}});
  document.addEventListener('keydown',function(e){if(e.key==='Escape'&&(S.screen==='history'||S.screen==='publish')){S.screen='editor';sync();}});
  window.addEventListener('resize',fit);
  // Resizable right sidebar (min 240px, max 60% of viewport, as useResizableWidth)
  var g=document.getElementById('grip'),r=document.getElementById('right'),drag=null;
  function setW(w){w=Math.min(Math.max(w,240),Math.max(240,Math.round(innerWidth*.6)));r.style.setProperty('--rw',w+'px');g.setAttribute('aria-valuenow',w);fit();}
  g.addEventListener('pointerdown',function(e){g.setPointerCapture(e.pointerId);drag={x:e.clientX,w:r.offsetWidth};});
  g.addEventListener('pointermove',function(e){if(drag)setW(drag.w+drag.x-e.clientX);});
  g.addEventListener('pointerup',function(){drag=null;});
  g.addEventListener('keydown',function(e){var d=e.key==='ArrowLeft'?1:e.key==='ArrowRight'?-1:0;if(d){e.preventDefault();setW(r.offsetWidth+d*24);}});
  sync();
})();
