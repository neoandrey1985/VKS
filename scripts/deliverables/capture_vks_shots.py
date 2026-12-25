# -*- coding: utf-8 -*-
"""Снимки «Конференции ВКС» → build/shots/*.jpg (2160×1215).

Снимает только экраны текущего меню: конференции, доска, профиль, заявки на регистрацию, пользователи, FAQ, Support, журнал событий, вход, лобби, фон.
Демо-стримы не нужны — UI VKS без планирования.

Usage: python3 scripts/deliverables/capture_vks_shots.py [имя ...]
Deps: playwright, pillow
"""
from __future__ import annotations

import functools
import pathlib
import sys
import threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "shots"
OUT.mkdir(parents=True, exist_ok=True)


def serve_frontend():
    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(ROOT / "frontend"))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{httpd.server_address[1]}/"

RESET = (
    "()=>{['loginmodal','accmodal','usersmodal','meetlive'].forEach(id=>{"
    "const m=document.getElementById(id);if(m)m.classList.remove('open');});"
    "const lobby=document.getElementById('ml_lobby');if(lobby)lobby.hidden=true;"
    "const sheet=document.getElementById('ml_settings_panel');if(sheet)sheet.hidden=true;"
    "const t=document.getElementById('toast');if(t)t.classList.remove('show');"
    "if(typeof mlStopPreview==='function')try{mlStopPreview();}catch(e){}"
    "if(typeof mlStopSetPreview==='function')try{mlStopSetPreview();}catch(e){}}"
)

SHOTS = {
    "conferences": [
        "()=>{setPerm('editor');applyPerms();updateRoleBtn();"
        "try{localStorage.removeItem('pwa_banner_hide');sessionStorage.setItem('confHubTab','rooms');}catch(e){}"
        "const soon=new Date(Date.now()+40*60*1000);const pad=n=>String(n).padStart(2,'0');"
        "const at=soon.getFullYear()+'-'+pad(soon.getMonth()+1)+'-'+pad(soon.getDate())+'T'+pad(soon.getHours())+':'+pad(soon.getMinutes());"
        "ST.rooms=[{id:'cplan01',title:'Планёрка команды',mode:'saved',host:'admin',agendaMode:'manual',agenda:['Открыть встречу','Решения'],"
        "schedule:{at:at,who:'Анна, Борис',note:'Итоги спринта'},"
        "protocol:[{at:Date.parse('2026-12-21T09:00:00'),sprint:0,title:'Планёрка команды',durationSec:1500,who:['Анна','Борис'],polls:['Закрыть итоги спринта'],actions:['Анна готовит отчёт'],rec:'',transcript:[{who:'Анна',text:'Открываем планёрку'}],summary:'Договорились закрыть итоги спринта.'}],"
        "chat:[{sprint:0,lines:[{name:'Анна',text:'Спасибо'}]}],rec:[{sprint:0,url:'api/meetings/recordings/demo.webm'}]}];"
        "views();activate('conferences');window.scrollTo(0,0);}"
    ],
    "board": [
        "()=>{setPerm('editor');applyPerms();updateRoleBtn();views();activate('board');window.scrollTo(0,0);}"
    ],
    "profile": [
        "()=>{AUTH.mode='server';AUTH.token='demo';AUTH.username='admin';AUTH.user='Администратор';"
        "AUTH.role='ADMIN';AUTH.member='Администратор';setPerm('admin');applyPerms();updateRoleBtn();"
        "views();activate('profile');window.scrollTo(0,0);}"
    ],
    "faq": [
        "()=>{setPerm('editor');applyPerms();updateRoleBtn();views();activate('faq');window.scrollTo(0,0);}"
    ],
    "support": [
        "()=>{setPerm('editor');applyPerms();updateRoleBtn();views();activate('support');window.scrollTo(0,0);}"
    ],
    "audit": [
        "()=>{setPerm('admin');applyPerms();updateRoleBtn();views();activate('audit');window.scrollTo(0,0);}"
    ],
    "regs": [
        "()=>{setPerm('admin');applyPerms();updateRoleBtn();AUTH.mode='server';AUTH.token='demo';"
        "window.fetch=async(url,opt)=>{const u=String(url);"
        "if(u.indexOf('/users')>=0)return {ok:true,json:async()=>[{username:'anna@example.com',name:'Анна',email:'anna@example.com',role:'VIEWER',active:false,pending:true}]};"
        "return {ok:false,json:async()=>({})};};"
        "views();activate('regs');window.scrollTo(0,0);}"
    ],
    "users": [
        "()=>{setPerm('admin');applyPerms();updateRoleBtn();AUTH.mode='server';AUTH.token='demo';"
        "window.fetch=async(url,opt)=>{const u=String(url);"
        "if(u.indexOf('/users')>=0)return {ok:true,json:async()=>["
        "{username:'admin',name:'Администратор',email:'',role:'ADMIN',active:true,pending:false},"
        "{username:'anna@example.com',name:'Анна',email:'anna@example.com',role:'EDITOR',active:true,pending:false},"
        "{username:'boris@example.com',name:'Борис',email:'boris@example.com',role:'VIEWER',active:true,pending:false}"
        "]};"
        "return {ok:false,json:async()=>({})};};"
        "views();activate('users');window.scrollTo(0,0);}"
    ],
    "login": [
        "()=>{activate('conferences');window.scrollTo(0,0);openLogin();}"
    ],
    "register": [
        "()=>{activate('conferences');window.scrollTo(0,0);openLogin();showLoginPane(true);"
        "document.getElementById('rg_name').value='Анна';"
        "document.getElementById('rg_email').value='anna@example.com';}"
    ],
    "lobby": [
        "async()=>{setPerm('editor');applyPerms();updateRoleBtn();activate('conferences');"
        "const m=document.getElementById('meetlive');"
        "document.getElementById('ml_title').textContent='Планёрка команды';"
        "mlStatus('Проверьте камеру и микрофон');"
        "meetPrefs().bg='none';meetPrefs().avatar='mira';meetPrefs().lowCpu=false;"
        "meetPrefs().camOn=false;meetPrefs().micOn=true;meetPrefs().mirror=true;"
        "document.getElementById('ml_pref_mic').checked=true;document.getElementById('ml_pref_cam').checked=false;"
        "document.getElementById('ml_pref_mirror').checked=true;"
        "const grow=document.getElementById('ml_guest_row');if(grow)grow.hidden=true;"
        "const prow=document.getElementById('ml_pass_row');if(prow)prow.hidden=true;"
        "const er=document.getElementById('ml_e2ee_row');if(er)er.hidden=true;"
        "mlSyncLookControls();mlLobby(true);m.classList.add('open');"
        "if(typeof mlWinSet==='function')mlWinSet('win');"
        "const fill=document.getElementById('ml_micfill');if(fill)fill.style.width='62%';"
        "mlPaintBgGrid(document.getElementById('ml_lobby_bg'), meetPrefs().bg);"
        "if(typeof mlPaintAvGrids==='function')mlPaintAvGrids();"
        "if(typeof mlPreview==='function')await mlPreview();"
        "await new Promise(r=>setTimeout(r,1400));}"
    ],
    "conf_bg": [
        "async()=>{setPerm('editor');applyPerms();updateRoleBtn();activate('conferences');"
        "const tab=document.querySelector('#v_conferences [data-conf-set=\"bg\"]');"
        "if(tab)tab.click();window.scrollTo(0,0);"
        "await new Promise(r=>setTimeout(r,400));"
        "const body=document.querySelector('#v_conferences .conf-set-body');"
        "if(body){body.scrollIntoView({block:'start'});window.scrollBy(0,-80);}}"
    ],
    "room": [
        "()=>{setPerm('editor');applyPerms();updateRoleBtn();activate('conferences');"
        "ST.rooms=[{id:'cplan01',title:'Планёрка команды',mode:'saved',host:'admin',agendaMode:'manual',agenda:['Открыть встречу','Решения','Следующие шаги']}];"
        "const m=document.getElementById('meetlive');"
        "document.getElementById('ml_title').textContent='Планёрка команды';"
        "LIVE.ritual='cplan01';LIVE.joinedAt=Date.now()-125000;LIVE.agendaIdx=0;LIVE.hideSelf=false;LIVE.canAdmin=true;LIVE.room={localParticipant:{identity:'me'}};"
        "mlLobby(false);m.classList.add('open');if(typeof mlWinSet==='function')mlWinSet('max');"
        "if(typeof mlHostBarPaint==='function')mlHostBarPaint();"
        "const chat=document.getElementById('ml_chat');if(chat)chat.hidden=false;"
        "const cin=document.getElementById('ml_chat_in');if(cin)cin.placeholder='Сообщение… · @ассистент · /ai';"
        "const grid=document.getElementById('ml_grid');if(grid){grid.innerHTML='';"
        "[['me','Вы'],['ann','Анна'],['bor','Борис']].forEach(([id,name])=>{"
        "const t=document.createElement('div');t.className='ml-tile';t.dataset.id=id;"
        "t.innerHTML='<div class=\"ml-videos\"><div class=\"ml-ph\">'+name.slice(0,1)+'</div></div><div class=\"ml-name\">'+name+'</div><div class=\"ml-micbadge\">🎤</div>';"
        "grid.appendChild(t);});}"
        "LIVE.netQ={me:'excellent',ann:'good',bor:'poor'};"
        "document.querySelectorAll('#ml_grid .ml-tile').forEach(t=>mlNetBadge(t,t.dataset.id));"
        "mlCaptionPaint('Анна','Субтитры поверх видео');"
        "LIVE.agendaDone={0:true};LIVE.actions=[{id:'a1',text:'Анна пришлёт итог',done:false}];LIVE.joins=[{at:Date.now(),who:'Анна',dir:'join'}];"
        "const side=document.getElementById('ml_side');if(side)side.hidden=false;"
        "mlAgendaPaint();mlStagePaint();mlLayout();}"
    ],
    "conf_sound": [
        "async()=>{setPerm('editor');applyPerms();updateRoleBtn();activate('conferences');"
        "const hub=document.querySelector('#v_conferences [data-conf-tab=\"settings\"]');"
        "if(hub)hub.click();"
        "const tab=document.querySelector('#v_conferences [data-conf-set=\"sound\"]');"
        "if(tab)tab.click();window.scrollTo(0,0);"
        "await new Promise(r=>setTimeout(r,500));"
        "const body=document.querySelector('#v_conferences .conf-set-body');"
        "if(body){body.scrollIntoView({block:'start'});window.scrollBy(0,-80);}}"
    ],
    "conf_rights": [
        "async()=>{setPerm('editor');applyPerms();updateRoleBtn();activate('conferences');"
        "const tab=document.querySelector('#v_conferences [data-conf-set=\"rights\"]');"
        "if(tab)tab.click();window.scrollTo(0,0);"
        "await new Promise(r=>setTimeout(r,300));"
        "const body=document.querySelector('#v_conferences .conf-set-body');"
        "if(body){body.scrollIntoView({block:'start'});window.scrollBy(0,-80);}}"
    ],
}


def save_shot(pg, name: str) -> None:
    raw = OUT / (name + "_raw.png")
    pg.screenshot(path=str(raw))
    im = Image.open(raw).convert("RGB")
    if im.size != (2160, 1215):
        im = im.resize((2160, 1215))
    im.save(OUT / (name + ".jpg"), quality=88)
    for _ in range(20):
        try:
            raw.unlink()
            break
        except PermissionError:
            pg.wait_for_timeout(200)
    print("captured", name)


def main() -> None:
    want = sys.argv[1:] or list(SHOTS)
    app = serve_frontend()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name in want:
            if name not in SHOTS:
                raise SystemExit(f"unknown shot: {name}; known: {', '.join(SHOTS)}")
            ctx = browser.new_context(viewport={"width": 1440, "height": 810}, device_scale_factor=1.5)
            pg = ctx.new_page()
            pg.goto(app)
            pg.wait_for_function("() => typeof activate === 'function' && typeof NAV !== 'undefined'")
            pg.wait_for_timeout(400)
            pg.evaluate(RESET)
            pg.wait_for_timeout(200)
            for js in SHOTS[name]:
                pg.evaluate(js)
            pg.wait_for_timeout(900)
            pg.evaluate("()=>{const t=document.getElementById('toast');if(t)t.classList.remove('show');}")
            save_shot(pg, name)
            ctx.close()
        browser.close()
    print("done ->", OUT)


if __name__ == "__main__":
    main()
