#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import mimetypes
import os
import re
import shutil
import subprocess
import threading
import time
from collections import Counter
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

VERSION = '1.3.0'
CONFIG = 'collection_catalog.json'
DEFAULT_OUT = 'Collection_Catalog'
META_REL = Path('metadata/catalog_metadata.json')

IMG = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp', '.tif', '.tiff'}
PDF = {'.pdf'}
ROM = {'.bin', '.hex', '.rom', '.cos'}
TEXT = {'.txt', '.md', '.rtf', '.asm', '.lst', '.bas', '.c', '.h', '.py', '.pl', '.json', '.yaml', '.yml', '.toml', '.ini', '.cfg', '.sch', '.kicad_sch', '.kicad_pcb'}
ARCH = {'.zip', '.7z', '.tar', '.gz', '.tgz', '.bz2', '.xz'}
SHEET = {'.xls', '.xlsx', '.csv', '.ods'}

JUNK = {'.DS_Store', 'Thumbs.db', '.apdisk', '.VolumeIcon.icns', '.localized'}
JUNKDIR = {
    '__MACOSX', '.AppleDouble', '.Spotlight-V100', '.Trashes', '.fseventsd',
    '.TemporaryItems', '.DocumentRevisions-V100', '.@__thumb',
    '.download-butler-index.lock',
}

# Download Butler provenance files are source metadata, not collection content.
DB_META_SUFFIX = '.download-info.md'
DB_INDEX_NAME = 'Download Butler Index.md'

DEFAULT_CFG = {
    'title': 'Computer Collection',
    'catalog_dir': DEFAULT_OUT,
    'sections': [{
        'path': 'Netronics',
        'title': 'Netronics',
        'description': 'COSMAC/1802 systems, documentation, software, restoration material, and reference photographs.',
    }],
    'manuals_index': 'Manuals/IBM/Browse/index.csv',
    'thumbnail_size': 360,
    'pdf_previews': True,
    'image_thumbnails': True,
}
DEFAULT_META = {'_schema': 1, 'entries': {}}

# Descriptive, collection-oriented labels, not official IBM classifications.
DEFAULT_MANUAL_CATEGORIES = {
    'series_labels': {
        'GA19': 'AS/400 and iSeries system handbooks',
        'GA22': 'Mainframe hardware and system documentation',
        'GC24': 'VM and z/VM publications',
        'GC28': 'MVS, OS/390 and related products',
        'GC33': 'CICS, MQ, GDDM and related products',
        'GC41': 'AS/400 and iSeries publications',
        'GG24': 'IBM technical support and ITSO publications',
        'SA22': 'z/OS and mainframe system documentation',
        'SA23': 'z/OS system and security documentation',
        'SA41': 'AS/400 hardware and installation',
        'SC09': 'Programming languages, compilers and databases',
        'SC21': 'System/34, System/36, System/38 and AS/400',
        'SC24': 'VM and z/VM publications',
        'SC26': 'Storage, data management and programming',
        'SC28': 'MVS, OS/390 and related products',
        'SC30': 'Network control and communications',
        'SC31': 'Communications, networking and related products',
        'SC33': 'CICS, MQ, GDDM and related products',
        'SC34': 'CICS, ISPF and related products',
        'SC35': 'DFSMS and storage administration',
        'SC41': 'AS/400, iSeries and IBM i',
        'SG24': 'IBM Redbooks',
        'SY28': 'MVS and OS/390 diagnosis',
        'SY44': 'AS/400 service and repair',
        'Other': 'Other publication-number formats',
        'Unmatched': 'No matched IBM metadata',
    },
    'product_families': [
        {'label': 'AS/400, iSeries and IBM i',
         'series': ['SC41', 'SA41', 'SY44', 'GA19', 'GC41'],
         'patterns': [r'\b(?:AS\s*[/_-]?\s*400|OS\s*[/_-]?\s*400|iSeries|i5/OS|System\s+i|IBM\s+i|PC\s+Support/400|RPG/400|COBOL/400)\b']},
        {'label': 'System/34', 'patterns': [r'\b(?:System\s*[/_-]?\s*34|S/34)\b']},
        {'label': 'System/36', 'patterns': [r'\b(?:System\s*[/_-]?\s*36|S/36)\b']},
        {'label': 'System/38', 'patterns': [r'\b(?:System\s*[/_-]?\s*38|S/38)\b']},
        {'label': 'System/360, 370, 390 and IBM Z',
         'patterns': [r'\b(?:System\s*[/_-]?\s*(?:360|370|390)|S\s*/\s*(?:360|370|390)|zSeries|System\s+z|IBM\s+z|Parallel\s+Sysplex)\b']},
        {'label': 'MVS, OS/390 and z/OS',
         'series': ['SY28'],
         'patterns': [r'\b(?:MVS|OS\s*/\s*(?:390|VS[12]?)|z/OS|JES[23]|TSO/E)\b']},
        {'label': 'VM, VM/ESA and z/VM',
         'patterns': [r'\b(?:VM(?:/SP|/ESA|/XA|/370)?|z/VM|Virtual\s+Machine(?:/Enterprise)?\s+Systems?\s+Architecture)\b']},
        {'label': 'DOS/VS, VSE and z/VSE',
         'patterns': [r'\b(?:DOS/(?:VS|VSE)|VSE(?:/ESA|/SP)?|z/VSE)\b']},
        {'label': 'RS/6000, AIX and Power Systems',
         'patterns': [r'\b(?:RS\s*/\s*6000|AIX|POWER Systems|pSeries|System\s+p)\b']},
        {'label': 'IBM PC, PS/1, PS/2 and PC DOS',
         'patterns': [r'\b(?:IBM\s+PC|PC\s+DOS|PS\s*/\s*[12]|Personal System/2|Personal Computer(?:/AT|/XT)?|ThinkPad)\b']},
        {'label': 'OS/2', 'patterns': [r'\bOS\s*/\s*2\b']},
        {'label': 'CICS', 'patterns': [r'\bCICS\b']},
        {'label': 'IMS', 'patterns': [r'\bIMS\b|\bInformation Management System\b']},
        {'label': 'Db2 and SQL', 'patterns': [r'\b(?:DB2|DataBase\s+2|SQL(?:/400|/DS)?|QMF)\b']},
        {'label': 'SNA, APPN and networking',
         'patterns': [r'\b(?:SNA|APPN|APPC|VTAM|Token[- ]Ring|TCP/IP|SDLC|X\.25|Communications Server|Personal Communications|NetView)\b']},
        {'label': 'Storage, tape and DFSMS',
         'patterns': [r'\b(?:DFSMS\w*|Magstar|Tape|Disk Storage|Storage Server|DASD|Optical Library|Storage Manager)\b']},
        {'label': 'Printing and AFP',
         'patterns': [r'\b(?:AFP|Advanced Function Presentation|Infoprint|Printers?|Print Services Facility)\b']},
        {'label': 'Programming languages and tools',
         'patterns': [r'\b(?:COBOL|RPG(?:\s*(?:II|III|IV))?|PL/I|FORTRAN|Assembler|REXX|C\+\+|Java|Compiler|Programming Language)\b']},
    ],
}


CSS = '''
.panel.manual-controls{position:relative;overflow:visible;z-index:5}
.manual-filter{min-width:0}.manual-filter>span{display:block;font-weight:650;font-size:.9rem;margin-bottom:.4rem}.manual-filter details{position:relative}.manual-choice-summary{min-height:2.5rem;cursor:pointer;border:1px solid var(--line);border-radius:7px;padding:.65rem;background:#fff;overflow-wrap:anywhere}.manual-choice-summary::marker{color:var(--accent)}.manual-choice-popup{position:absolute;z-index:12;min-width:100%;width:min(430px,calc(100vw - 3rem));padding:.65rem;background:#fff;border:1px solid var(--line);border-radius:8px;box-shadow:0 6px 24px rgba(30,50,70,.17)}.manual-filter:last-child .manual-choice-popup{right:0}.manual-choice-list{max-height:17rem;overflow-y:auto;margin:.4rem 0}.manual-controls .manual-choice-item{display:grid;grid-template-columns:auto 1fr auto;align-items:center;gap:.55rem;margin:0;padding:.5rem .3rem;font-weight:400;cursor:pointer;border-bottom:1px solid #edf0f2}.manual-controls .manual-choice-item[hidden]{display:none}.manual-controls .manual-choice-item input{width:auto;margin:0;accent-color:var(--accent)}.manual-choice-item small{color:var(--muted);font-variant-numeric:tabular-nums}.manual-choice-item:hover{background:var(--soft)}.manual-choice-actions,.manual-filter-actions{display:flex;align-items:center;justify-content:space-between;gap:.5rem;margin-top:.5rem}.manual-choice-actions button,.manual-filter-actions button{white-space:nowrap}.manual-choice-actions button:last-child{color:#fff;background:var(--accent)}@media(max-width:900px){.manual-choice-popup{position:relative;width:100%}.manual-filter-actions{align-items:flex-start;flex-wrap:wrap}}
.manual-nav{color:#fff;font-weight:650}.manual-controls label{display:block;font-weight:650;font-size:.9rem;margin-bottom:.4rem}.manual-controls input,.manual-controls select{padding:.65rem;border:1px solid var(--line);border-radius:7px;width:100%;font:inherit;color:var(--text);background:#fff}.manual-filters{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:.8rem;margin-top:1rem}.manual-results{margin-top:1rem}.manual-result{display:flex;align-items:center;justify-content:space-between;gap:1rem;padding:1rem;border-bottom:1px solid var(--line)}.manual-result h3{font-size:1rem;margin:0 0 .35rem}.manual-families{margin-top:.3rem}.manual-description{margin:.4rem 0 0;font-size:.9rem}.manual-links{display:flex;flex-wrap:wrap;gap:.4rem;flex-shrink:0}.manual-pagination{display:flex;justify-content:center;align-items:center;gap:1rem;margin:1rem 0}.manual-pagination button:disabled{opacity:.45;cursor:default}@media(max-width:760px){.manual-result{align-items:flex-start;flex-direction:column}.manual-nav{font-size:.85rem}}
:root{--bg:#f4f6f8;--panel:#fff;--text:#1f2933;--muted:#657789;--line:#d9e1e7;--accent:#315d80;--soft:#eaf2f7;--good:#22734a;--warn:#9a6500;--shadow:0 2px 9px rgba(30,50,70,.08)}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
header{background:#172d3e;color:#fff;padding:1rem 1.4rem}.head{max-width:1500px;margin:auto;display:flex;align-items:center;gap:1rem}.brand{font-weight:750;color:#fff}.search{margin-left:auto;min-width:min(520px,48vw);position:relative}.search input{width:100%;padding:.65rem .8rem;border:0;border-radius:8px}.results{display:none;position:absolute;right:0;top:44px;width:min(700px,92vw);max-height:65vh;overflow:auto;background:#fff;color:var(--text);border:1px solid var(--line);border-radius:9px;box-shadow:0 9px 30px rgba(0,0,0,.2);z-index:20}.hit{padding:.7rem;border-bottom:1px solid #edf0f2}.hit small{display:block;color:var(--muted);margin-top:.2rem}
main{max-width:1500px;margin:auto;padding:1.25rem}.crumbs{font-size:.9rem;color:var(--muted);display:flex;gap:.38rem;flex-wrap:wrap;margin-bottom:1rem}.hero{margin-bottom:1rem}.hero h1{margin:.15rem 0 .35rem}.sub{color:var(--muted);max-width:950px}.stats{display:flex;gap:.45rem;flex-wrap:wrap;margin-top:.6rem}.pill,.tag{display:inline-block;border:1px solid #d2dee6;background:var(--soft);border-radius:999px;padding:.22rem .5rem;font-size:.78rem}.tag{border-radius:5px;margin:.12rem .1rem .02rem 0;background:#eef3f6}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:1rem}.card,.folder,.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;box-shadow:var(--shadow);overflow:hidden}.folder,.panel,.body{padding:1rem}.folder h3,.body h3{margin:.1rem 0 .4rem}.thumb{height:190px;background:#e7ecef;display:flex;align-items:center;justify-content:center;border-bottom:1px solid var(--line);overflow:hidden}.thumb img{width:100%;height:100%;object-fit:cover}.icon{font-size:3rem}.meta{font-size:.8rem;color:var(--muted)}.path{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:.78rem;overflow-wrap:anywhere;color:var(--muted)}
.list{background:#fff;border:1px solid var(--line);border-radius:12px;overflow:hidden;box-shadow:var(--shadow)}.row{display:grid;grid-template-columns:54px minmax(240px,2fr) minmax(150px,1fr) 90px;gap:.65rem;align-items:center;padding:.55rem .8rem;border-bottom:1px solid #edf0f2}.row:last-child{border-bottom:0}.mini{width:46px;height:46px;border-radius:6px;object-fit:cover;background:#e7ecef;display:flex;align-items:center;justify-content:center}
.detail{display:grid;grid-template-columns:minmax(300px,520px) minmax(320px,1fr);gap:1.2rem}.preview img{max-width:100%;height:auto;display:block;margin:auto}.button,button{display:inline-block;border:1px solid #bccbd5;background:#fff;border-radius:7px;padding:.5rem .75rem;cursor:pointer}.primary{background:var(--accent);border-color:var(--accent);color:#fff}.editor{display:none}dl{display:grid;grid-template-columns:145px 1fr;gap:.45rem .8rem}dt{font-weight:650}dd{margin:0;overflow-wrap:anywhere}form label{display:block;font-size:.84rem;font-weight:650;margin:.65rem 0 .22rem}form input,form textarea,form select{width:100%;padding:.55rem;border:1px solid #bccbd5;border-radius:6px}form textarea{min-height:85px;resize:vertical}.reviewed{color:var(--good)}.needs_review{color:var(--warn)}footer{max-width:1500px;margin:2rem auto;padding:1rem 1.25rem;color:var(--muted);font-size:.8rem}
.details-link{white-space:nowrap;font-size:.82rem}.card-actions{display:flex;justify-content:flex-end;margin-top:.55rem}.file-actions{display:flex;justify-content:flex-end}.source-note{font-size:.78rem;color:var(--muted);margin-top:.25rem}.source-note strong{color:var(--text)}.provenance{margin-top:1.2rem;padding-top:1rem;border-top:1px solid var(--line)}.provenance h2{font-size:1.05rem;margin:.1rem 0 .7rem}.provenance-context{white-space:pre-wrap;line-height:1.45}
.lightbox{display:none;position:fixed;inset:0;background:rgba(10,18,24,.94);z-index:1000;color:#fff}.lightbox.open{display:flex;flex-direction:column}.lightbox-top{display:flex;align-items:center;gap:.8rem;padding:.7rem 1rem;background:rgba(0,0,0,.35)}.lightbox-title{font-weight:650;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.lightbox-spacer{flex:1}.lightbox-btn{background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.28);color:#fff;border-radius:7px;padding:.45rem .7rem;cursor:pointer}.lightbox-stage{position:relative;flex:1;display:flex;align-items:center;justify-content:center;min-height:0;padding:1rem 4.5rem}.lightbox-stage img{max-width:100%;max-height:100%;object-fit:contain;box-shadow:0 4px 24px rgba(0,0,0,.45)}.lightbox-nav{position:absolute;top:50%;transform:translateY(-50%);font-size:2rem;width:3rem;height:4rem;display:flex;align-items:center;justify-content:center}.lightbox-prev{left:.8rem}.lightbox-next{right:.8rem}.lightbox-bottom{display:flex;gap:.7rem;align-items:center;justify-content:center;padding:.7rem 1rem;background:rgba(0,0,0,.35)}.lightbox-bottom a{color:#fff}
@media(max-width:760px){.detail{grid-template-columns:1fr}.row{grid-template-columns:48px 1fr}.optional{display:none}.search{min-width:0;flex:1}.lightbox-stage{padding:.75rem 3rem}.lightbox-nav{width:2.3rem;height:3.2rem;font-size:1.5rem}}
'''

JS = r'''
let IDX=null,LIGHTBOX_ITEMS=[],LIGHTBOX_INDEX=-1;const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#039;'}[c]));
async function loadIdx(){if(IDX)return IDX;if(window.CATALOG_INDEX){IDX=window.CATALOG_INDEX;return IDX}const r=document.documentElement.dataset.root||'.';IDX=await(await fetch(r+'/assets/catalog-index.json')).json();return IDX}
async function search(q){const box=document.getElementById('results');q=q.trim().toLowerCase();if(q.length<2){box.style.display='none';return}const toks=q.split(/\s+/),idx=await loadIdx(),root=document.documentElement.dataset.root||'.';const hits=idx.filter(x=>{const h=(x.title+' '+x.path+' '+(x.description||'')+' '+(x.tags||[]).join(' ')+' '+JSON.stringify(x.provenance||{})).toLowerCase();return toks.every(t=>h.includes(t))}).slice(0,80);box.innerHTML=hits.length?hits.map(x=>{if(x.kind==='folder')return `<div class="hit"><a href="${esc(root+'/'+x.catalog_href)}"><b>${esc(x.title)}</b></a><small>${esc(x.path)}</small>${x.description?`<small>${esc(x.description)}</small>`:''}</div>`;const primary=x.kind==='image'?'#':root+'/'+x.original_href;const attrs=x.kind==='image'?`onclick="openSearchImage('${String(x.path).replace(/'/g,"\\'")}');return false"`:'target="_blank" rel="noopener"';const source=(x.provenance?.section_title||x.provenance?.source_page_title||'');return `<div class="hit"><a href="${esc(primary)}" ${attrs}><b>${esc(x.title)}</b></a> · <a href="${esc(root+'/'+x.catalog_href)}">Details</a><small>${esc(x.path)}</small>${x.description?`<small>${esc(x.description)}</small>`:''}${source?`<small>Source: ${esc(source)}</small>`:''}</div>`}).join(''):'<div class="hit">No matches.</div>';const nav=document.querySelector('.manual-nav');if(nav){const hit=document.createElement('div');hit.className='hit';const link=document.createElement('a');link.textContent='Search IBM manuals for “'+q+'”';link.href=nav.href+'?q='+encodeURIComponent(q);hit.append(link);box.prepend(hit)}box.style.display='block'}
async function editor(){try{const r=await fetch('/api/status',{cache:'no-store'});if(r.ok&&(await r.json()).editor)document.querySelectorAll('.editor').forEach(x=>x.style.display='block')}catch(e){}}
async function saveMeta(ev){ev.preventDefault();const f=ev.target,p={path:f.dataset.path};for(const x of f.elements){if(!x.name)continue;p[x.name]=x.value}p.tags=(p.tags||'').split(',').map(x=>x.trim()).filter(Boolean);const s=document.getElementById('save-status');s.textContent='Saving…';const r=await fetch('/api/metadata',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)}),j=await r.json();if(!r.ok){s.textContent='Error: '+(j.error||r.status);return false}s.textContent='Saved. Reloading…';setTimeout(()=>location.reload(),250);return false}
function collectLightbox(){const seen=new Set();LIGHTBOX_ITEMS=[];for(const x of document.querySelectorAll('[data-lightbox="gallery"]')){const key=x.dataset.details;if(seen.has(key))continue;seen.add(key);LIGHTBOX_ITEMS.push({src:x.dataset.src,original:x.dataset.original,details:x.dataset.details,title:x.dataset.title||''})}}
function ensureLightbox(){let lb=document.getElementById('catalog-lightbox');if(lb)return lb;lb=document.createElement('div');lb.id='catalog-lightbox';lb.className='lightbox';lb.innerHTML='<div class="lightbox-top"><div id="lightbox-title" class="lightbox-title"></div><div class="lightbox-spacer"></div><button class="lightbox-btn" onclick="closeLightbox()">✕ Close</button></div><div class="lightbox-stage"><button class="lightbox-btn lightbox-nav lightbox-prev" onclick="lightboxStep(-1)">‹</button><img id="lightbox-image"><button class="lightbox-btn lightbox-nav lightbox-next" onclick="lightboxStep(1)">›</button></div><div class="lightbox-bottom"><a id="lightbox-original" target="_blank" rel="noopener">Open original</a><span>·</span><a id="lightbox-details">Details</a></div>';document.body.appendChild(lb);return lb}
function showLightbox(i){if(!LIGHTBOX_ITEMS.length)return;LIGHTBOX_INDEX=(i+LIGHTBOX_ITEMS.length)%LIGHTBOX_ITEMS.length;const x=LIGHTBOX_ITEMS[LIGHTBOX_INDEX],lb=ensureLightbox(),im=document.getElementById('lightbox-image');im.src=x.src;im.alt=x.title;document.getElementById('lightbox-title').textContent=`${x.title} (${LIGHTBOX_INDEX+1} of ${LIGHTBOX_ITEMS.length})`;document.getElementById('lightbox-original').href=x.original;document.getElementById('lightbox-details').href=x.details;lb.classList.add('open');document.body.style.overflow='hidden'}
function openLightbox(el){if(!LIGHTBOX_ITEMS.length)collectLightbox();const i=LIGHTBOX_ITEMS.findIndex(x=>x.details===el.dataset.details);showLightbox(Math.max(0,i));return false}
async function openSearchImage(path){const idx=await loadIdx(),root=document.documentElement.dataset.root||'.',x=idx.find(a=>a.path===path);if(!x)return false;LIGHTBOX_ITEMS=[{src:root+'/'+x.original_href,original:root+'/'+x.original_href,details:root+'/'+x.catalog_href,title:x.title}];showLightbox(0);return false}
function lightboxStep(d){showLightbox(LIGHTBOX_INDEX+d)}function closeLightbox(){const lb=document.getElementById('catalog-lightbox');if(lb)lb.classList.remove('open');document.body.style.overflow='';const im=document.getElementById('lightbox-image');if(im)im.src=''}
document.addEventListener('keydown',e=>{const lb=document.getElementById('catalog-lightbox');if(!lb||!lb.classList.contains('open'))return;if(e.key==='Escape')closeLightbox();else if(e.key==='ArrowLeft')lightboxStep(-1);else if(e.key==='ArrowRight')lightboxStep(1)});
document.addEventListener('DOMContentLoaded',()=>{const q=document.getElementById('q');if(q)q.addEventListener('input',()=>search(q.value));collectLightbox();editor()});
'''


MANUAL_JS = r'''
document.addEventListener('DOMContentLoaded', () => {
  const data = window.MANUAL_INDEX || [], $ = id => document.getElementById(id);
  const query = $('manual-query');
  const pageSize = 50;
  let page = 0, matches = [];
  const node = (tag, text, cls) => { const e = document.createElement(tag); if(text !== undefined) e.textContent=text; if(cls) e.className=cls; return e; };
  const seriesInfo=new Map(), familyCounts=new Map(), yearCounts=new Map();
  let unclassified=0, unknownYear=0;
  const formatCounts={original:0,converted:0,both:0,'original-only':0,'converted-only':0};
  const availability=(x,f)=>{const o=x.original.length>0,c=x.converted.length>0;return ({original:o,converted:c,both:o&&c,'original-only':o&&!c,'converted-only':c&&!o})[f]||false;};
  for(const x of data){
    const item=seriesInfo.get(x.series)||{label:x.series_label||'',count:0};
    item.count++; seriesInfo.set(x.series,item);
    const families=x.product_families||[];
    if(!families.length) unclassified++;
    for(const f of families) familyCounts.set(f,(familyCounts.get(f)||0)+1);
    if(x.year) yearCounts.set(x.year,(yearCounts.get(x.year)||0)+1); else unknownYear++;
    for(const f of Object.keys(formatCounts)) if(availability(x,f)) formatCounts[f]++;
  }
  // Reusable native disclosure with checkboxes; no Ctrl/Command click needed.
  const filters=[];
  function multiselect(id,allLabel,options){
    const details=$(id), chosen=new Set(), optionRows=[];
    const summary=node('summary',allLabel,'manual-choice-summary');
    const popup=node('div',undefined,'manual-choice-popup');
    const actions=node('div',undefined,'manual-choice-actions');
    const clear=node('button','Clear selection'); clear.type='button';
    const done=node('button','Done'); done.type='button';
    actions.append(clear,done);
    const search=node('input'); search.type='search'; search.placeholder='Find an option…';
    search.setAttribute('aria-label','Find '+allLabel.toLowerCase());
    if(options.length>12) popup.append(search);
    const list=node('div',undefined,'manual-choice-list'); popup.append(list,actions);
    function updateSummary(){
      summary.textContent=chosen.size===0?allLabel:chosen.size===1?
        options.find(o=>chosen.has(o.value)).label:chosen.size+' selected';
      summary.title=chosen.size?options.filter(o=>chosen.has(o.value)).map(o=>o.label).join(', '):allLabel;
    }
    for(const o of options){
      const label=node('label',undefined,'manual-choice-item'), check=node('input');
      check.type='checkbox'; check.value=o.value;
      label.append(check,node('span',o.label),node('small',o.count.toLocaleString()));
      list.append(label); optionRows.push({label,check});
      check.addEventListener('change',()=>{
        if(check.checked) chosen.add(o.value); else chosen.delete(o.value);
        updateSummary(); filter();
      });
    }
    search.addEventListener('input',()=>{
      const term=search.value.trim().toLowerCase();
      for(const r of optionRows) r.label.hidden=!r.label.textContent.toLowerCase().includes(term);
    });
    function reset(){chosen.clear();for(const r of optionRows)r.check.checked=false;updateSummary();}
    clear.addEventListener('click',()=>{reset();filter();});
    done.addEventListener('click',()=>{details.open=false;summary.focus();});
    details.append(summary,popup); filters.push({details,reset});
    details.addEventListener('toggle',()=>{
      if(details.open) for(const f of filters) if(f.details!==details)f.details.open=false;
    });
    return chosen;
  }
  const toOption=(value,label,count)=>({value,label,count});
  const series=multiselect('manual-series','All series',[...seriesInfo.entries()].sort((a,b)=>a[0].localeCompare(b[0]))
    .filter(([code])=>code).map(([code,info])=>toOption(code,info.label?code+' — '+info.label:code,info.count)));
  const familyOptions=[...familyCounts.entries()].sort((a,b)=>a[0].localeCompare(b[0])).map(([label,count])=>toOption(label,label,count));
  if(unclassified) familyOptions.push(toOption('__unclassified__','Unclassified',unclassified));
  const family=multiselect('manual-family','All product families',familyOptions);
  const yearOptions=[...yearCounts.entries()].sort((a,b)=>a[0].localeCompare(b[0])).map(([value,count])=>toOption(value,value,count));
  if(unknownYear) yearOptions.push(toOption('__unknown__','Unknown year',unknownYear));
  const year=multiselect('manual-year','All years',yearOptions);
  const format=multiselect('manual-format','All manuals',[
    ['original','Original available'],['converted','Converted available'],['both','Both versions'],
    ['original-only','Original only'],['converted-only','Converted only']
  ].map(([value,label])=>toOption(value,label,formatCounts[value])));
  document.addEventListener('click',event=>{for(const f of filters)if(!f.details.contains(event.target))f.details.open=false;});
  document.addEventListener('keydown',event=>{if(event.key==='Escape')for(const f of filters)if(f.details.open){f.details.open=false;f.details.querySelector('summary').focus();}});
  $('manual-clear-filters').addEventListener('click',()=>{for(const f of filters){f.reset();f.details.open=false;}filter();});
  const haystacks=data.map(x=>[x.publication,x.title,x.year,x.description,x.series,x.series_label,...(x.product_families||[])].join(' ').toLowerCase());
  function render() {
    const results = $('manual-results'); results.replaceChildren();
    for (const item of matches.slice(page*pageSize,(page+1)*pageSize)) {
      const row = node('article',undefined,'manual-result');
      const info = node('div');
      const preferred = item.original[0] || item.converted[0];
      const heading = node('h3'); const titleLink = node('a',item.title);
      titleLink.href = preferred.href; titleLink.target='_blank'; titleLink.rel='noopener';
      heading.append(titleLink); info.append(heading);
      info.append(node('div',[item.publication,item.year,item.series_label?item.series+' — '+item.series_label:item.series].filter(Boolean).join(' · '),'meta'));
      if(item.product_families?.length) info.append(node('div',item.product_families.join(' · '),'meta manual-families'));
      if(item.description) info.append(node('p',item.description,'manual-description'));
      const links = node('div',undefined,'manual-links');
      const available = [['Original PDF',item.original],['Converted PDF',item.converted]];
      for(const [label, files] of available) files.forEach((file,i)=>{
        const link=node('a',label+(files.length>1?' '+(i+1):''),'button');
        link.href=file.href; link.target='_blank'; link.rel='noopener'; link.title=file.name;
        links.append(link);
      });
      row.append(info,links); results.append(row);
    }
    if(!matches.length) results.append(node('p','No matching manuals.','manual-result'));
    const pages=Math.max(1, Math.ceil(matches.length/pageSize));
    $('manual-count').textContent=matches.length.toLocaleString()+' of '+data.length.toLocaleString()+' publications';
    $('manual-page').textContent='Page '+(page+1)+' of '+pages;
    $('manual-prev').disabled=page===0; $('manual-next').disabled=page+1>=pages;
  }
  function filter() {
    const tokens=query.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
    matches=data.filter((x,i)=>{
      if(series.size&&!series.has(x.series)||year.size&&!year.has(x.year||'__unknown__'))return false;
      const families=x.product_families||[];
      if(family.size&&!families.some(v=>family.has(v))&&!(family.has('__unclassified__')&&!families.length))return false;
      if(format.size&&![...format].some(v=>availability(x,v)))return false;
      return tokens.every(t=>haystacks[i].includes(t));
    }); page=0; render();
  }
  query.value=new URLSearchParams(location.search).get('q')||'';
  query.addEventListener('input',filter);
  $('manual-prev').addEventListener('click',()=>{page--;render();});
  $('manual-next').addEventListener('click',()=>{page++;render();});
  filter();
});
'''


def esc(x):
    return html.escape(str(x), quote=True)


def readj(p, d):
    if not p.exists():
        return d
    return json.loads(p.read_text(encoding='utf-8'))


def writej(p, d):
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_suffix(p.suffix + '.tmp')
    t.write_text(json.dumps(d, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    t.replace(p)


def title(name):
    s = Path(name).stem.replace('_', ' ').replace('-', ' ')
    return re.sub(r'\s+', ' ', s).strip() or name


def kind(p):
    x = p.suffix.lower()
    if x in IMG:
        return 'image'
    if x in PDF:
        return 'pdf'
    if x in ROM:
        return 'rom'
    if x in SHEET:
        return 'spreadsheet'
    if x in TEXT:
        return 'text'
    if x in ARCH:
        return 'archive'
    return 'file'


def icon(k):
    return {
        'folder': '📁', 'image': '🖼️', 'pdf': '📕', 'rom': '💾',
        'spreadsheet': '📊', 'text': '📄', 'archive': '🗜️',
    }.get(k, '📄')


def size(n):
    v = float(n)
    for u in ['B', 'KB', 'MB', 'GB', 'TB']:
        if v < 1024 or u == 'TB':
            return f'{v:.0f} {u}' if u == 'B' else f'{v:.1f} {u}'
        v /= 1024


def is_download_butler_metadata(p: Path) -> bool:
    n = p.name.casefold()
    return n.endswith(DB_META_SUFFIX.casefold()) or n == DB_INDEX_NAME.casefold()


def skip(p):
    return (
        p.name in JUNK
        or p.name in JUNKDIR
        or p.name.startswith('._')
        or p.name.startswith('.ArchiveServiceTemp.')
        or p.suffix.lower() == '.crdownload'
        or is_download_butler_metadata(p)
    )


def tags(rel):
    out = []
    for x in re.split(r'[/_.()\-\s]+', rel.lower()):
        if (
            len(x) > 2
            and not x.isdigit()
            and x not in {'the', 'and', 'for', 'with', 'from', 'netronics', 'computer', 'collection', 'pdf', 'jpg', 'jpeg', 'png'}
            and x not in out
        ):
            out.append(x)
    return out[:18]


def auto_desc(rel, k):
    folder = Path(rel).parent.name
    t = {
        'image': 'Reference image', 'pdf': 'PDF document', 'rom': 'ROM/software image',
        'spreadsheet': 'Spreadsheet', 'text': 'Text/source document', 'archive': 'Archive',
    }.get(k, 'File')
    return f'{t} associated with {folder}.' if folder and folder != '.' else f'{t}.'


def parse_download_butler_sidecar(path: Path) -> dict:
    """Read Download Butler JSON-compatible YAML front matter without PyYAML."""
    try:
        lines = path.read_text(encoding='utf-8').splitlines()
    except (OSError, UnicodeError):
        return {}
    if not lines or lines[0].strip() != '---':
        return {}

    data = {}
    found_end = False
    for line in lines[1:]:
        if line.strip() == '---':
            found_end = True
            break
        if ':' not in line:
            continue
        key, value = line.split(':', 1)
        key, value = key.strip(), value.strip()
        if not key:
            continue
        try:
            data[key] = json.loads(value)
        except Exception:
            data[key] = value.strip('"\'')
    if not found_end:
        return {}

    try:
        ver = int(data.get('download_butler_metadata_version', 0))
    except (TypeError, ValueError):
        ver = 0
    if ver < 1:
        return {}
    return data


def provenance_source_label(prov: dict) -> str:
    return str(prov.get('section_title') or prov.get('source_page_title') or '').strip()


def provenance_html(prov: dict) -> str:
    if not prov:
        return ''
    rows = ''

    def row(label, value):
        nonlocal rows
        if value not in ('', None):
            rows += f'<dt>{esc(label)}</dt><dd>{esc(value)}</dd>'

    row('Section', prov.get('section_title'))
    row('Description', prov.get('description'))
    row('Link text', prov.get('link_text'))
    row('Link title', prov.get('link_title'))
    row('Downloaded', prov.get('downloaded'))
    if prov.get('source_page_url'):
        label = prov.get('source_page_title') or prov.get('source_page_url')
        rows += f'<dt>Source page</dt><dd><a href="{esc(prov["source_page_url"])}" target="_blank" rel="noopener">{esc(label)}</a></dd>'
    elif prov.get('source_page_title'):
        row('Source page', prov.get('source_page_title'))
    if prov.get('download_url'):
        rows += f'<dt>Original download</dt><dd><a href="{esc(prov["download_url"])}" target="_blank" rel="noopener">{esc(prov["download_url"])}</a></dd>'
    if prov.get('page_context'):
        rows += f'<dt>Page context</dt><dd class="provenance-context">{esc(prov["page_context"])}</dd>'
    if not rows:
        return ''
    return f'<div class="provenance"><h2>Download provenance</h2><dl>{rows}</dl></div>'


class Builder:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.cfg_path = self.root / CONFIG
        if not self.cfg_path.exists():
            writej(self.cfg_path, DEFAULT_CFG)
        self.cfg = readj(self.cfg_path, DEFAULT_CFG)
        self.out = self.root / self.cfg.get('catalog_dir', DEFAULT_OUT)
        self.meta_path = self.out / META_REL
        if not self.meta_path.exists():
            writej(self.meta_path, DEFAULT_META)
        self.meta = readj(self.meta_path, DEFAULT_META)
        self.entries = self.meta.setdefault('entries', {})
        self.items = []
        self.sections = []
        self.provenance_cache = {}
        self.manual_root = None
        self.manuals = []
        self.manual_files = set()
        try:
            from PIL import Image
            self.Image = Image
        except Exception:
            self.Image = None
        self.pdftoppm = shutil.which('pdftoppm')

    def provenance_for(self, rel):
        if rel in self.provenance_cache:
            return self.provenance_cache[rel]
        sidecar = self.root / (rel + DB_META_SUFFIX)
        prov = parse_download_butler_sidecar(sidecar) if sidecar.is_file() else {}
        # Require the sidecar to name this file when filename is present.
        declared = str(prov.get('filename') or '').strip()
        if declared and declared != Path(rel).name:
            prov = {}
        self.provenance_cache[rel] = prov
        return prov

    def info(self, rel, k, isdir=False):
        m = self.entries.get(rel, {})
        prov = {} if isdir else self.provenance_for(rel)
        description = m.get('description') or prov.get('description') or (
            f'Folder containing {title(Path(rel).name)} material.' if isdir else auto_desc(rel, k)
        )
        return {
            'title': m.get('title') or title(Path(rel).name),
            'description': description,
            'tags': m.get('tags') or tags(rel),
            'status': m.get('status') or ('reviewed' if m else 'auto'),
            'meta': m,
            'provenance': prov,
        }

    def manual_categories(self):
        path = self.manual_root / 'manual_categories.json'
        if not path.exists():
            try:
                with path.open('x', encoding='utf-8') as f:
                    json.dump(DEFAULT_MANUAL_CATEGORIES, f, ensure_ascii=False, indent=2)
                    f.write('\n')
            except FileExistsError:
                pass
        cfg = json.loads(path.read_text(encoding='utf-8'))
        labels = cfg.get('series_labels', {})
        families = cfg.get('product_families', [])
        if not isinstance(labels, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in labels.items()):
            raise ValueError('manual_categories.json: series_labels must map codes to labels')
        if not isinstance(families, list):
            raise ValueError('manual_categories.json: product_families must be a list')
        compiled = []
        seen = set()
        for f in families:
            label = f['label']
            if not isinstance(label, str) or not label.strip() or label in seen:
                raise ValueError('manual_categories.json: product family labels must be unique, nonempty strings')
            seen.add(label)
            patterns = f.get('patterns', [])
            series = f.get('series', [])
            if not isinstance(patterns, list) or not all(isinstance(v, str) for v in patterns):
                raise ValueError('manual_categories.json: patterns must be a list of regex strings')
            if not isinstance(series, list) or not all(isinstance(v, str) for v in series):
                raise ValueError('manual_categories.json: series must be a list of strings')
            compiled.append((label, set(series), [re.compile(v, re.I) for v in patterns]))
        return labels, compiled

    def load_manuals(self):
        """Read the generated IBM index, not the source directories or PDFs."""
        self.manuals = []
        self.manual_files = set()
        self.manual_root = None
        configured = self.cfg.get('manuals_index', 'Manuals/IBM/Browse/index.csv')
        if not configured:
            return
        index = (self.root / configured).resolve()
        if not index.is_relative_to(self.root):
            raise ValueError('Manual index must be inside the collection root')
        if not index.is_file():
            return
        self.manual_root = index.parent.parent
        labels, families = self.manual_categories()
        # Only publish PDFs explicitly listed in the index, never arbitrary files.
        def paths(row, key, folder):
            result = []
            values = json.loads(row[key])
            if not isinstance(values, list):
                raise ValueError(f'Invalid {key} in manual index')
            for value in values:
                rel = Path(value)
                source = self.manual_root / rel
                resolved = source.resolve()
                allowed = (self.manual_root / folder).resolve()
                if (rel.is_absolute() or '..' in rel.parts or
                    not resolved.is_relative_to(allowed) or
                    not resolved.is_relative_to(self.root) or
                    resolved.suffix.lower() != '.pdf'):
                    raise ValueError(f'Invalid manual path: {value}')
                # Missing files are omitted, not displayed as broken links.
                if not resolved.is_file():
                    continue
                relative = source.relative_to(self.root).as_posix()
                self.manual_files.add(relative)
                target = self.out / 'manuals' / 'index.html'
                result.append({'href': quote(os.path.relpath(source, target.parent).replace(os.sep, '/'), safe='/'),
                               'name': source.name})
            return result
        with index.open(encoding='utf-8', newline='') as stream:
            reader = csv.DictReader(stream)
            required = {'publication', 'title', 'year', 'description', 'series',
                        'original_paths', 'converted_paths'}
            if not required.issubset(reader.fieldnames or []):
                raise ValueError(f'Invalid manual index columns: {index}')
            for row in reader:
                original = paths(row, 'original_paths', 'Original')
                converted = paths(row, 'converted_paths', 'Converted/pdf')
                if original or converted:
                    haystack = row['title'] + ' ' + row['description']
                    family_labels = [label for label, series, patterns in families
                                     if row['series'] in series or any(p.search(haystack) for p in patterns)]
                    self.manuals.append({k: row[k] for k in ('publication', 'title', 'year', 'description', 'series')}
                                        | {'original': original, 'converted': converted,
                                           'series_label': labels.get(row['series'], ''),
                                           'product_families': family_labels})

    def is_manual_source(self, path):
        return self.manual_root is not None and path.is_relative_to(self.manual_root)

    def render_manuals(self):
        if self.manual_root is None:
            return
        page = self.out / 'manuals' / 'index.html'
        page.parent.mkdir(parents=True, exist_ok=True)
        (self.out / 'assets/manuals-index.js').write_text(
            'window.MANUAL_INDEX = ' + json.dumps(self.manuals, ensure_ascii=True) + ';\n', encoding='utf-8')
        (self.out / 'assets/manuals.js').write_text(MANUAL_JS, encoding='utf-8')
        body = """
<nav class="crumbs"><a href="../index.html">Computer Collection</a><span>›</span>Manuals</nav>
<div class="hero"><h1>IBM Manuals</h1><p class="sub">Search original IBM PDFs and converted BookManager manuals. Original editions are preferred when available.</p></div>
<div class="panel manual-controls">
  <label for="manual-query">Search titles, publication numbers, and descriptions</label>
  <input id="manual-query" type="search" placeholder="e.g. SC41, OS/400, token ring">
  <div class="manual-filters">
    <div class="manual-filter"><span id="manual-series-label">Series</span><details aria-labelledby="manual-series-label" id="manual-series"></details></div>
    <div class="manual-filter"><span id="manual-family-label">Product family</span><details aria-labelledby="manual-family-label" id="manual-family"></details></div>
    <div class="manual-filter"><span id="manual-year-label">Year</span><details aria-labelledby="manual-year-label" id="manual-year"></details></div>
    <div class="manual-filter"><span id="manual-format-label">PDF availability</span><details aria-labelledby="manual-format-label" id="manual-format"></details></div>
  </div>
  <div class="manual-filter-actions"><span class="meta">Matching any selected value within each filter, and all active filters together.</span><button type="button" id="manual-clear-filters">Clear filters</button></div>
  <p class="meta" id="manual-count" aria-live="polite"></p>
  <p class="meta">Series descriptions are collection-oriented. Product families are inferred from publication metadata and may overlap.</p>
</div>
<div id="manual-results" class="list manual-results"></div>
<div class="manual-pagination"><button id="manual-prev">Previous</button><span id="manual-page"></span><button id="manual-next">Next</button></div>
<noscript>Enable JavaScript to search the combined index.</noscript>
<script defer src="../assets/manuals-index.js"></script><script defer src="../assets/manuals.js"></script>
"""
        page.write_text(self.shell(page, 'IBM Manuals', body), encoding='utf-8')

    def scan(self):
        self.items = []
        self.sections = []
        for sc in self.cfg.get('sections', []):
            base = self.root / sc['path']
            if self.is_manual_source(base):
                continue
            sec = {'cfg': sc, 'path': sc['path'], 'missing': not base.is_dir(), 'files': [], 'dirs': []}
            if base.is_dir():
                for dp, dn, fn in os.walk(base):
                    d = Path(dp)
                    dn[:] = [x for x in dn if not skip(d / x) and not self.is_manual_source(d / x)]
                    if d != base:
                        r = d.relative_to(self.root).as_posix()
                        sec['dirs'].append(r)
                        self.items.append({'path': r, 'kind': 'folder', 'is_dir': True, **self.info(r, 'folder', True)})
                    for n in fn:
                        p = d / n
                        if skip(p):
                            continue
                        try:
                            st = p.stat()
                        except OSError:
                            continue
                        r = p.relative_to(self.root).as_posix()
                        k = kind(p)
                        it = {'path': r, 'kind': k, 'is_dir': False, 'size': st.st_size, 'mtime': st.st_mtime, **self.info(r, k)}
                        sec['files'].append(it)
                        self.items.append(it)
            self.sections.append(sec)

    def clean(self):
        self.out.mkdir(parents=True, exist_ok=True)
        for n in ['browse', 'items', 'thumbnails', 'assets', 'manuals']:
            p = self.out / n
            if p.exists():
                shutil.rmtree(p)
        (self.out / 'assets').mkdir()
        (self.out / 'browse').mkdir()
        (self.out / 'items').mkdir()
        (self.out / 'thumbnails').mkdir()
        (self.out / 'assets/catalog.css').write_text(CSS, encoding='utf-8')
        (self.out / 'assets/catalog.js').write_text(JS, encoding='utf-8')

    def dirpage(self, rel):
        return self.out / 'browse' / Path(rel) / 'index.html'

    def itempage(self, rel):
        return self.out / 'items' / Path(rel) / 'index.html'

    def href(self, page, target):
        return quote(os.path.relpath(target, page.parent).replace(os.sep, '/'), safe='/:%?=&+#')

    def rootref(self, page):
        r = os.path.relpath(self.out, page.parent).replace(os.sep, '/')
        return '.' if r == '.' else quote(r, safe='/')

    def shell(self, page, ttl, body):
        r = self.rootref(page)
        home = self.href(page, self.out / 'index.html')
        manual_href = self.href(page, self.out / 'manuals' / 'index.html')
        manual_nav = (f'<a class="manual-nav" href="{esc(manual_href)}">Manuals</a>'
                      if self.manual_root is not None else '')
        return f'''<!doctype html><html lang="en" data-root="{esc(r)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(ttl)}</title><link rel="stylesheet" href="{esc(r)}/assets/catalog.css"></head><body><header><div class="head"><a class="brand" href="{esc(home)}">{esc(self.cfg.get('title','Computer Collection'))}</a>{manual_nav}<div class="search"><input id="q" type="search" placeholder="Search catalog…"><div id="results" class="results"></div></div></div></header><main>{body}</main><footer>Generated by Collection Catalog v{VERSION} • {datetime.now().strftime('%Y-%m-%d %H:%M')}</footer><script src="{esc(r)}/assets/catalog-index.js"></script><script src="{esc(r)}/assets/catalog.js"></script></body></html>'''

    def crumbs(self, page, rel, item=False):
        ps = Path(rel).parts
        b = [f'<a href="{esc(self.href(page,self.out/"index.html"))}">Computer Collection</a>']
        cur = Path()
        lim = len(ps) - 1 if item else len(ps)
        for p in ps[:lim]:
            cur /= p
            b += ['<span>›</span>', f'<a href="{esc(self.href(page,self.dirpage(cur.as_posix())))}">{esc(p)}</a>']
        if item:
            b += ['<span>›</span>', esc(ps[-1])]
        return '<nav class="crumbs">' + ''.join(b) + '</nav>'

    def thumb(self, rel, k):
        src = self.root / rel
        h = hashlib.sha1(rel.encode()).hexdigest()
        dst = self.out / 'thumbnails' / h[:2] / (h + '.jpg')
        if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
            return dst
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if k == 'image' and self.Image:
                im = self.Image.open(src)
                n = int(self.cfg.get('thumbnail_size', 360))
                im.thumbnail((n, n))
                if im.mode not in ('RGB', 'L'):
                    im = im.convert('RGB')
                im.save(dst, 'JPEG', quality=82, optimize=True)
                return dst
            if k == 'pdf' and self.pdftoppm and self.cfg.get('pdf_previews', True):
                pref = str(dst.with_suffix(''))
                subprocess.run(
                    [self.pdftoppm, '-f', '1', '-singlefile', '-jpeg', '-scale-to', '600', str(src), pref],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=40,
                )
                made = Path(pref + '.jpg')
                return made if made.exists() else None
        except Exception:
            return None
        return None

    def master(self):
        page = self.out / 'index.html'
        cards = []
        total = 0
        for s in self.sections:
            sc = s['cfg']
            cnt = Counter(x['kind'] for x in s['files'])
            total += len(s['files'])
            if s['missing']:
                cards.append(f'<div class="folder"><h3>{esc(sc.get("title",s["path"]))}</h3><p>{esc(sc.get("description",""))}</p><div class="meta">Directory not found</div></div>')
                continue
            cards.append(f'<div class="folder"><h3><a href="{esc(self.href(page,self.dirpage(s["path"])))}">{esc(sc.get("title",s["path"]))}</a></h3><p>{esc(sc.get("description",""))}</p><div class="stats"><span class="pill">{len(s["files"])} files</span><span class="pill">{cnt["image"]} images</span><span class="pill">{cnt["pdf"]} PDFs</span></div></div>')
        if self.manual_root is not None:
            total += len(self.manuals)
            cards.append(f'<div class="folder"><h3><a href="manuals/index.html">Manuals</a></h3><p>IBM technical publications, original and converted PDFs.</p><div class="stats"><span class="pill">{len(self.manuals):,} publications</span></div></div>')
        body = f'<div class="hero"><h1>{esc(self.cfg.get("title","Computer Collection"))}</h1><p class="sub">Browseable catalog of the historical-computer archive. Sections can be enabled incrementally as their source directories are cleaned and organized.</p><div class="stats"><span class="pill">{sum(not s["missing"] for s in self.sections) + int(self.manual_root is not None)} enabled section(s)</span><span class="pill">{total} indexed files</span></div></div><div class="grid">{"".join(cards)}</div>'
        page.write_text(self.shell(page, self.cfg.get('title', 'Computer Collection'), body), encoding='utf-8')

    def render_dir(self, rel):
        page = self.dirpage(rel)
        page.parent.mkdir(parents=True, exist_ok=True)
        base = self.root / rel
        inf = self.info(rel, 'folder', True)
        dirs, files = [], []
        if base.is_dir():
            for p in sorted(base.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
                if skip(p) or self.is_manual_source(p):
                    continue
                r = p.relative_to(self.root).as_posix()
                if p.is_dir():
                    dirs.append((p, r, self.info(r, 'folder', True)))
                else:
                    st = p.stat()
                    k = kind(p)
                    files.append((p, r, k, st, self.info(r, k)))

        dhtml = ''.join(
            f'<div class="folder"><h3><a href="{esc(self.href(page,self.dirpage(r)))}">📁 {esc(i["title"])}</a></h3><p>{esc(i["description"])}</p></div>'
            for p, r, i in dirs
        )
        imgs = sum(k == 'image' for p, r, k, st, i in files)
        gallery = bool(files) and imgs / len(files) >= .45
        fhtml = []
        for p, r, k, st, i in files:
            det = self.itempage(r)
            det_href = self.href(page, det)
            orig = self.href(page, p)
            th = self.thumb(r, k)
            src = th or (p if k == 'image' else None)
            taghtml = ''.join(f'<span class="tag">{esc(t)}</span>' for t in i['tags'][:7])
            primary = '#' if k == 'image' else orig
            attrs = (
                f'data-lightbox="gallery" data-src="{esc(orig)}" data-original="{esc(orig)}" data-details="{esc(det_href)}" data-title="{esc(i["title"])}" onclick="return openLightbox(this)"'
                if k == 'image' else 'target="_blank" rel="noopener"'
            )
            source_label = provenance_source_label(i.get('provenance', {}))
            source_note = f'<div class="source-note"><strong>Source:</strong> {esc(source_label)}</div>' if source_label else ''
            if gallery:
                visual = f'<img src="{esc(self.href(page,src))}" loading="lazy">' if src else f'<span class="icon">{icon(k)}</span>'
                fhtml.append(f'<div class="card"><a class="thumb" href="{esc(primary)}" {attrs}>{visual}</a><div class="body"><h3><a href="{esc(primary)}" {attrs}>{esc(i["title"])}</a></h3><p>{esc(i["description"])}</p>{source_note}{taghtml}<div class="meta">{size(st.st_size)} • {esc(i["status"])}</div><div class="card-actions"><a class="button details-link" href="{esc(det_href)}">ⓘ Details</a></div></div></div>')
            else:
                visual = f'<img class="mini" src="{esc(self.href(page,src))}" loading="lazy">' if src else f'<div class="mini">{icon(k)}</div>'
                fhtml.append(f'<div class="row"><a href="{esc(primary)}" {attrs}>{visual}</a><div><a href="{esc(primary)}" {attrs}><b>{esc(i["title"])}</b></a><div class="path">{esc(p.name)}</div>{source_note}</div><div class="optional">{taghtml}</div><div class="file-actions"><a class="button details-link" href="{esc(det_href)}">ⓘ Details</a></div></div>')

        body = self.crumbs(page, rel) + f'<div class="hero"><h1>{esc(inf["title"])}</h1><p class="sub">{esc(inf["description"])}</p><div class="stats"><span class="pill">{len(dirs)} folders</span><span class="pill">{len(files)} files</span><span class="pill">{imgs} images</span></div></div>'
        if dirs:
            body += '<h2>Folders</h2><div class="grid">' + dhtml + '</div>'
        if files:
            body += '<h2>Files</h2><div class="' + ('grid' if gallery else 'list') + '">' + ''.join(fhtml) + '</div>'

        fm = inf['meta']
        ftags = ', '.join(fm.get('tags', []))
        fstatus = fm.get('status', 'reviewed' if fm else 'auto')
        body += f'''<div class="panel editor" style="margin-top:1rem"><h2>Edit folder metadata</h2><form data-path="{esc(rel)}" onsubmit="return saveMeta(event)"><label>Title</label><input name="title" value="{esc(fm.get('title',''))}" placeholder="{esc(title(Path(rel).name))}"><label>Description</label><textarea name="description">{esc(fm.get('description',''))}</textarea><label>Tags (comma separated)</label><input name="tags" value="{esc(ftags)}"><label>Manufacturer</label><input name="manufacturer" value="{esc(fm.get('manufacturer',''))}"><label>Historical notes</label><textarea name="historical_notes">{esc(fm.get('historical_notes',''))}</textarea><label>Collection notes</label><textarea name="collection_notes">{esc(fm.get('collection_notes',''))}</textarea><label>Restoration notes</label><textarea name="restoration_notes">{esc(fm.get('restoration_notes',''))}</textarea><label>Status</label><select name="status"><option value="auto" {'selected' if fstatus=='auto' else ''}>Auto description</option><option value="needs_review" {'selected' if fstatus=='needs_review' else ''}>Needs review</option><option value="reviewed" {'selected' if fstatus=='reviewed' else ''}>Reviewed</option></select><p><button class="primary" type="submit">Save folder metadata</button> <span id="save-status" class="meta"></span></p></form></div>'''
        page.write_text(self.shell(page, inf['title'], body), encoding='utf-8')

    def render_item(self, it):
        rel = it['path']
        src = self.root / rel
        page = self.itempage(rel)
        page.parent.mkdir(parents=True, exist_ok=True)
        i = self.info(rel, it['kind'])
        m = i['meta']
        prov = i.get('provenance', {})
        th = self.thumb(rel, it['kind'])
        if it['kind'] == 'image':
            prev = f'<a href="{esc(self.href(page,src))}"><img src="{esc(self.href(page,src))}"></a>'
        elif th:
            prev = f'<a href="{esc(self.href(page,src))}"><img src="{esc(self.href(page,th))}"></a>'
        else:
            prev = f'<div class="thumb" style="height:300px;border:0"><span class="icon">{icon(it["kind"])}</span></div>'

        fields = {k: m.get(k, '') for k in ['title', 'description', 'date', 'manufacturer', 'document_type', 'provenance', 'source_url', 'historical_notes', 'collection_notes', 'restoration_notes']}
        fields['tags'] = ', '.join(m.get('tags', []))
        fields['status'] = m.get('status', 'reviewed' if m else 'auto')
        notes = ''
        for k, l in [
            ('date', 'Date'), ('manufacturer', 'Manufacturer'), ('document_type', 'Document type'),
            ('provenance', 'Provenance'), ('historical_notes', 'Historical notes'),
            ('collection_notes', 'Collection notes'), ('restoration_notes', 'Restoration notes'),
        ]:
            if m.get(k):
                notes += f'<dt>{esc(l)}</dt><dd>{esc(m[k])}</dd>'
        if m.get('source_url'):
            notes += f'<dt>Source</dt><dd><a href="{esc(m["source_url"])}">{esc(m["source_url"])}</a></dd>'

        form = f'''<div class="editor"><hr><h2>Edit metadata</h2><form data-path="{esc(rel)}" onsubmit="return saveMeta(event)"><label>Title</label><input name="title" value="{esc(fields['title'])}" placeholder="{esc(title(src.name))}"><label>Description</label><textarea name="description">{esc(fields['description'])}</textarea><label>Tags (comma separated)</label><input name="tags" value="{esc(fields['tags'])}"><label>Date</label><input name="date" value="{esc(fields['date'])}"><label>Manufacturer</label><input name="manufacturer" value="{esc(fields['manufacturer'])}"><label>Document type</label><input name="document_type" value="{esc(fields['document_type'])}"><label>Provenance / source notes</label><textarea name="provenance">{esc(fields['provenance'])}</textarea><label>Source URL</label><input name="source_url" value="{esc(fields['source_url'])}"><label>Historical notes</label><textarea name="historical_notes">{esc(fields['historical_notes'])}</textarea><label>Collection notes</label><textarea name="collection_notes">{esc(fields['collection_notes'])}</textarea><label>Restoration notes</label><textarea name="restoration_notes">{esc(fields['restoration_notes'])}</textarea><label>Status</label><select name="status"><option value="auto" {'selected' if fields['status']=='auto' else ''}>Auto description</option><option value="needs_review" {'selected' if fields['status']=='needs_review' else ''}>Needs review</option><option value="reviewed" {'selected' if fields['status']=='reviewed' else ''}>Reviewed</option></select><p><button class="primary" type="submit">Save metadata</button> <span id="save-status" class="meta"></span></p></form></div>'''

        tgs = ''.join(f'<span class="tag">{esc(t)}</span>' for t in i['tags'])
        mod = datetime.fromtimestamp(it['mtime']).strftime('%Y-%m-%d %H:%M')
        prov_block = provenance_html(prov)
        body = self.crumbs(page, rel, True) + f'<div class="hero"><h1>{esc(i["title"])}</h1><p class="sub">{esc(i["description"])}</p></div><div class="detail"><div class="panel preview">{prev}</div><div class="panel"><p><a class="button primary" href="{esc(self.href(page,src))}">Open original file</a></p><dl><dt>Path</dt><dd class="path">{esc(rel)}</dd><dt>Type</dt><dd>{esc(it["kind"])}</dd><dt>Size</dt><dd>{size(it["size"])}</dd><dt>Modified</dt><dd>{esc(mod)}</dd><dt>Status</dt><dd class="{esc(i["status"])}">{esc(i["status"].replace("_"," "))}</dd>{notes}</dl><div>{tgs}</div>{prov_block}{form}</div></div>'
        page.write_text(self.shell(page, i['title'], body), encoding='utf-8')

    def build(self):
        t = time.time()
        self.load_manuals()
        self.scan()
        self.clean()
        self.render_manuals()
        self.master()
        ds = set()
        for s in self.sections:
            if not s['missing']:
                ds.add(s['path'])
                ds.update(s['dirs'])
        for r in sorted(ds, key=lambda x: (x.count('/'), x.lower())):
            self.render_dir(r)
        for i in self.items:
            if not i['is_dir']:
                self.render_item(i)

        idx = []
        for i in self.items:
            tar = self.dirpage(i['path']) if i['is_dir'] else self.itempage(i['path'])
            orig = '' if i['is_dir'] else quote(os.path.relpath(self.root / i['path'], self.out).replace(os.sep, '/'), safe='/')
            idx.append({
                'path': i['path'],
                'kind': i['kind'],
                'title': i['title'],
                'description': i['description'],
                'tags': i['tags'],
                'provenance': i.get('provenance', {}),
                'catalog_href': quote(os.path.relpath(tar, self.out).replace(os.sep, '/'), safe='/'),
                'original_href': orig,
            })
        writej(self.out / 'assets/catalog-index.json', idx)
        (self.out / 'assets/catalog-index.js').write_text('window.CATALOG_INDEX = ' + json.dumps(idx, ensure_ascii=False) + ';\n', encoding='utf-8')
        # Written last: the startup helper may reuse a completed build.
        writej(self.out / 'assets/build-state.json', {'version': VERSION, 'manual_files': sorted(self.manual_files)})
        return {
            'files': sum(not x['is_dir'] for x in self.items),
            'folders': sum(x['is_dir'] for x in self.items),
            'manuals': len(self.manuals),
            'seconds': round(time.time() - t, 2),
            'output': str(self.out),
        }


LOCK = threading.Lock()


class Server:
    def __init__(self, root, host, port, no_build=False):
        self.root = Path(root).resolve()
        self.b = Builder(self.root)
        if no_build:
            state = readj(self.b.out / 'assets/build-state.json', {})
            if state.get('version') != VERSION or not (self.b.out / 'index.html').is_file():
                raise ValueError('No completed compatible catalog build; run build first')
            paths = state.get('manual_files')
            if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
                raise ValueError('Invalid catalog build state; run build first')
            self.b.manual_files = set(paths)
        else:
            self.b.build()
        self.out = self.b.out.resolve()
        self.sections = [s['path'] for s in self.b.cfg.get('sections', [])]
        self.host = host
        self.port = port
        outer = self

        class H(BaseHTTPRequestHandler):
            def js(self, o, st=200):
                b = json.dumps(o, ensure_ascii=False).encode()
                self.send_response(st)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def safe(self, base, u):
                p = (base / unquote(u).lstrip('/')).resolve()
                try:
                    p.relative_to(base.resolve())
                    return p
                except ValueError:
                    return None

            def file(self, p):
                if not p.is_file():
                    return self.send_error(404)
                self.send_response(200)
                self.send_header('Content-Type', mimetypes.guess_type(p.name)[0] or 'application/octet-stream')
                self.send_header('Content-Length', str(p.stat().st_size))
                self.end_headers()
                with p.open('rb') as f:
                    shutil.copyfileobj(f, self.wfile)

            def do_GET(self):
                u = urlparse(self.path).path
                if u == '/api/status':
                    return self.js({'editor': True, 'version': VERSION})
                p = self.safe(outer.out, u)
                p = (p / 'index.html') if p and p.is_dir() else p
                if p and p.is_file():
                    return self.file(p)
                first = unquote(u.lstrip('/')).split('/', 1)[0]
                requested = unquote(u.lstrip('/'))
                if requested in outer.b.manual_files:
                    p = self.safe(outer.root, u)
                    if p and p.is_file():
                        return self.file(p)
                if first in outer.sections:
                    p = self.safe(outer.root, u)
                    if p and p.is_file():
                        return self.file(p)
                self.send_error(404)

            def do_POST(self):
                if urlparse(self.path).path != '/api/metadata':
                    return self.send_error(404)
                try:
                    n = int(self.headers.get('Content-Length', '0'))
                    p = json.loads(self.rfile.read(n))
                    rel = Path(p.get('path', '')).as_posix()
                    if not rel or rel.startswith('../') or rel.split('/', 1)[0] not in outer.sections:
                        return self.js({'error': 'Invalid/out-of-scope path'}, 400)
                    allowed = {
                        'title', 'description', 'tags', 'date', 'manufacturer', 'document_type',
                        'provenance', 'source_url', 'historical_notes', 'collection_notes',
                        'restoration_notes', 'status',
                    }
                    entry = {}
                    for k in allowed:
                        v = p.get(k)
                        if isinstance(v, str):
                            v = v.strip()
                        if v not in ('', [], None):
                            entry[k] = v
                    with LOCK:
                        meta = readj(outer.b.meta_path, DEFAULT_META)
                        ents = meta.setdefault('entries', {})
                        ents[rel] = entry
                        writej(outer.b.meta_path, meta)
                        outer.b = Builder(outer.root)
                        res = outer.b.build()
                        outer.out = outer.b.out.resolve()
                    return self.js({'ok': True, 'build': res})
                except Exception as ex:
                    return self.js({'error': str(ex)}, 500)

        self.H = H

    def serve(self):
        h = ThreadingHTTPServer((self.host, self.port), self.H)
        print(f'Collection Catalog editor: http://{self.host}:{self.port}/')
        if self.host == '0.0.0.0':
            print('WARNING: v1 has no authentication; use only on a trusted LAN.')
        try:
            h.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            h.server_close()


def init(root):
    r = Path(root).resolve()
    if not r.is_dir():
        raise SystemExit(f'Root does not exist: {r}')
    b = Builder(r)
    print('Config  :', b.cfg_path)
    print('Metadata:', b.meta_path)


def main():
    ap = argparse.ArgumentParser(description='Collection Catalog v' + VERSION)
    sp = ap.add_subparsers(dest='cmd', required=True)
    for n in ['init', 'build']:
        p = sp.add_parser(n)
        p.add_argument('root', type=Path)
    p = sp.add_parser('serve')
    p.add_argument('root', type=Path)
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=8080)
    p.add_argument('--no-build', action='store_true', help='Serve the previously completed catalog without rebuilding')
    a = ap.parse_args()
    if a.cmd == 'init':
        init(a.root)
    elif a.cmd == 'build':
        print(json.dumps(Builder(a.root).build(), indent=2))
        print('Open:', Builder(a.root).out / 'index.html')
    else:
        Server(a.root, a.host, a.port, no_build=a.no_build).serve()


if __name__ == '__main__':
    main()
