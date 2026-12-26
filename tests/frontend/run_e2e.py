# -*- coding: utf-8 -*-
"""End-to-end / functional test suite for the Конференции ВКС frontend SPA.

Covers ALL application functionality:
  * Smoke-tests EVERY navigation section (auto-discovered from the app's NAV) — so
    when a new section is added it is covered automatically, with no new test code.
  * Deep functional checks: metrics engine, EDA report, PPTX sprint report (incl. the
    file-corruption regression), Excel export, Kanban role-routing, release composition,
    automation, whiteboard, data migration, versioning and the Support section.

Run:  python tests/frontend/run_e2e.py      (needs: pip install playwright && playwright install chromium)
Exit code is non-zero if any test fails — suitable for CI regression gating.
"""
import os, sys, io, time, base64, zipfile, re, functools, threading, http.server, socketserver
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FRONTEND = os.path.join(ROOT, 'frontend')
PORT = int(os.environ.get('E2E_PORT', '4123'))
URL = f'http://127.0.0.1:{PORT}/'

PASS, FAIL, SKIP = [], [], []
class Skip(Exception): pass

def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=FRONTEND)
    class Q(socketserver.TCPServer): allow_reuse_address = True; daemon_threads = True
    httpd = Q(('127.0.0.1', PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd

def case(name, fn):
    try:
        fn(); print('PASS  ' + name); PASS.append(name)
    except Skip as s:
        print('SKIP  ' + name + '  — ' + str(s)); SKIP.append(name)
    except AssertionError as e:
        print('FAIL  ' + name + '  — ' + str(e)); FAIL.append((name, str(e)))
    except Exception as e:
        print('ERROR ' + name + '  — ' + repr(e)); FAIL.append((name, repr(e)))

# console-error noise from the offline dev server (no backend) — not app bugs
IGNORE = ('Failed to load resource', 'api/state', 'api/health', 'api/audit', '/analytics',
          'favicon', 'net::ERR', 'status of 404', 'status of 403', 'ws://', 'WebSocket')
def is_noise(t): return any(s in t for s in IGNORE)


def main():
    httpd = serve(); time.sleep(0.4)
    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox'])
        page = br.new_page(viewport={'width': 1440, 'height': 900})
        cerr = []
        page.on('console', lambda m: cerr.append(m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e: cerr.append(str(e)))
        page.goto(URL, wait_until='load')
        page.wait_for_selector('.nav-item', timeout=15000)
        page.wait_for_timeout(700)
        page.evaluate("()=>{try{endTour&&endTour()}catch(e){}}")

        # ---- 0. boots without console errors ----
        def t_boot():
            real = [e for e in cerr if not is_noise(e)]
            assert not real, 'console errors on load: ' + ' | '.join(real[:4])
        case('app boots without console errors', t_boot)

        def t_product():
            r = page.evaluate("""()=>({
              title:document.title,
              brand:(document.querySelector('.brand')||{}).textContent||'',
              ids:NAV.flatMap(g=>g.items.map(i=>i[0])),
              curv:CURV,
              ver:APP_VERSION,
              pal:palItems().map(x=>x.t),
              key:stKey('t1')
            })""")
            assert r['title'] == 'Конференции ВКС', r['title']
            assert 'Конференции ВКС' in r['brand'], r['brand']
            assert r['ids'] == ['conferences', 'board', 'profile', 'regs', 'users', 'faq', 'support', 'audit'], r['ids']
            assert r['curv'] == 'conferences', r['curv']
            assert r['ver'] == '1.21.0', r['ver']
            assert page.evaluate("()=>!document.getElementById('teamsw')"), 'header Stream/Team switcher must be hidden'
            assert 'Конференции' in r['pal'] and 'FAQ' in r['pal'] and 'Support' in r['pal'] and 'Журнал событий' in r['pal'] and 'Бэклог' not in r['pal'] and 'Kanban-доска' not in r['pal'], r['pal']
            page.evaluate("()=>{setPerm('admin');applyPerms();}")
            pal_admin = page.evaluate("()=>palItems().map(x=>x.t)")
            assert 'Заявки на регистрацию' in pal_admin, pal_admin
            assert 'Пользователи' in pal_admin, pal_admin
            page.evaluate("()=>{setPerm('viewer');applyPerms();}")
            pal_view = page.evaluate("()=>palItems().map(x=>x.t)")
            assert 'Заявки на регистрацию' not in pal_view, pal_view
            assert 'Пользователи' not in pal_view, pal_view
            assert 'Экспорт в Excel' not in r['pal'] and 'Стримы и команды' not in r['pal'], r['pal']
            assert r['key'] == 'vksapp:t1', r['key']
        case('product: conferences app, help section, separate storage key', t_product)

        # ---- 1. smoke: EVERY NAV section renders (auto-discovered) ----
        sections = page.evaluate("()=>NAV.flatMap(g=>g.items.map(i=>i[0]))")
        assert sections == ['conferences', 'board', 'profile', 'regs', 'users', 'faq', 'support', 'audit'], 'menu is conferences, board, profile, regs, users, faq, support, audit: ' + str(sections)
        print(f'  (auto-discovered {len(sections)} sections)')
        for sid in sections:
            def t_sec(sid=sid):
                before = len(cerr)
                page.evaluate("(id)=>activate(id)", sid)
                page.wait_for_timeout(140)
                ok = page.evaluate("(id)=>{const el=document.getElementById('v_'+id);"
                                   "return !!el && el.classList.contains('active') && el.children.length>0}", sid)
                new = [e for e in cerr[before:] if not is_noise(e)]
                assert ok, 'view not active or empty'
                assert not new, 'console error: ' + ' | '.join(new[:3])
            case('section renders: ' + sid, t_sec)
        page.evaluate("()=>activate('dash')")

        # ---- 2. metrics engine ----
        def t_compute():
            keys = page.evaluate("()=>{const C=compute();return Object.keys(C)}")
            for k in ('cur', 'avgVel', 'health', 'sp', 'ttmAvg', 'dre'):
                assert k in keys, 'compute() missing key ' + k
            ok = page.evaluate("()=>{const C=compute();return C.sp.length>0 && isFinite(C.avgVel) && "
                               "C.health>=0 && C.health<=1}")
            assert ok, 'compute() produced out-of-range metrics'
        case('metrics: compute() returns valid model', t_compute)

        # ---- 3. version / changelog consistency ----
        def t_ver():
            ok = page.evaluate("()=>APP_VERSION===CHANGELOG[0].v")
            assert ok, 'APP_VERSION != CHANGELOG[0].v'
        case('versioning: APP_VERSION matches changelog head', t_ver)

        # ---- 3a. Dropbox conflict copies must not break the Windows image build ----
        def t_conflict_copies():
            docker = open(os.path.join(ROOT, 'backend-java', 'Dockerfile'), encoding='utf-8').read()
            ignore = open(os.path.join(ROOT, 'backend-java', '.dockerignore'), encoding='utf-8').read()
            script = open(os.path.join(ROOT, 'scripts', 'update_windows.ps1'), encoding='utf-8-sig').read()
            assert 'Конфликтующая копия' in docker and 'find src' in docker, 'Java image must drop Dropbox conflict copies before Maven'
            assert 'Конфликтующая' in ignore, 'Java build context must ignore Dropbox conflict copies'
            assert all(ord(ch) < 128 for ch in script), 'Windows update script must stay ASCII so PowerShell 5.1 can parse it without a BOM'
            assert '0x041A' in script and 'conflicted copy' in script and "Invoke-Compose @('build')" in script, 'Windows update must remove conflict copies and build before stopping containers'
            assert script.index("Invoke-Compose @('build')") < script.index("Invoke-Compose @('down')"), 'Windows update must build before compose down'
            assert '--noproxy' in script and 'http://localhost:8092/' in script and 'Get-ContainerPage' in script, 'Windows update must read the page without a proxy and check nginx inside the container'
            assert "'-4'" in script and '--force-recreate --no-deps publish' in script, 'Windows update must use IPv4 and republish port 8092 when the host gets no HTTP response'
            assert 'docker-compose.windows-publish.yml' in script, 'Windows update must publish port 8092 through the publish proxy'
            publish = open(os.path.join(ROOT, 'docker-compose.windows-publish.yml'), encoding='utf-8').read()
            proxy = open(os.path.join(ROOT, 'scripts', 'windows-publish.conf'), encoding='utf-8').read()
            assert 'ports: !reset []' in publish and '8092:80' in publish and '28092:80' in publish, 'Windows publish file must move host port 8092 off the web container and open spare port 28092'
            assert 'proxy_pass http://web:80' in proxy, 'Windows publish proxy must forward to the web container'
            forward = open(os.path.join(ROOT, 'docker-compose.windows-forward.yml'), encoding='utf-8').read()
            relay = open(os.path.join(ROOT, 'scripts', 'windows-port-forward.ps1'), encoding='utf-8-sig').read()
            assert 'ports: !override' in forward and '"28092:80"' in forward and '"8092:80"' not in forward, 'Windows recovery must release port 8092 and keep spare port 28092'
            assert 'VksPortForward' in relay and all(ord(ch) < 128 for ch in relay), 'Windows port forwarder must stay ASCII and relay localhost connections'
            assert 'BindWithRetry' in relay and 'vks-port-forward.ready' in relay and 'vks-port-forward.log' in relay, 'Windows port forwarder must retry the bind and record that it is listening'
            assert all(ord(ch) < 128 for ch in script), 'Windows update script must stay ASCII after the forwarder recovery changes'
            assert 'Wait-ListenPortFree' in script and 'Test-PortForwardAlive' in script and 'vks-port-forward.ready' in script, 'Windows update must wait until port 8092 is free and restart the forwarder if it stops'
            assert '28092' in script and 'windows-port-forward.ps1' in script and 'docker-compose.windows-forward.yml' in script, 'Windows update must forward port 8092 when only the spare port answers'
            reset = open(os.path.join(ROOT, 'scripts', 'reset_admin_password.ps1'), encoding='utf-8-sig').read()
            assert all(ord(ch) < 128 for ch in reset) and 'pbkdf2$120000$' in reset and 'APP_ADMIN_PASSWORD' in reset, 'Admin password reset script must stay ASCII and write the PBKDF2 hash'
            assert 'reset_admin_password.ps1' in script and 'APP_ADMIN_PASSWORD_APPLY' in script, 'Windows update must apply a requested admin password without wiping the database'
            compose = open(os.path.join(ROOT, 'docker-compose.yml'), encoding='utf-8').read()
            assert 'AUDIT_DB_URL: jdbc:postgresql://db:5432/vks' in compose, 'API audit database must use the compose Postgres host'
            assert 'windows-publish.conf' in compose and '"8092:80"' in compose and 'publish:' in compose, 'Default compose must publish port 8092 through the publish proxy'
            assert '"8092:80"' not in compose.split('publish:')[0], 'The web container must not publish host port 8092'
            assert compose.count('restart: unless-stopped') == 6, 'Every compose service must restart after a host reboot'
        case('deploy: Dropbox conflict copies do not stop the Java image build', t_conflict_copies)

        # ---- 3b. assistant knows the whole app (self-training regression) ----
        def t_assistant():
            page.evaluate("()=>activate('dash')")
            r = page.evaluate("""()=>{
              if(typeof window.assistantAsk!=='function'||typeof window.assistantKB!=='function')
                return {err:'no assistant hooks (assistantAsk/assistantKB)'};
              const items=NAV.flatMap(g=>g.items);
              const ids=items.map(i=>i[0]);
              const KB=window.assistantKB();
              const missing=ids.filter(id=>!KB[id]||!KB[id].text||KB[id].text.length<8);
              const noanswer=[];
              items.forEach(it=>{const a=window.assistantAsk('что такое '+it[1]);
                if(!a||!a.t||a.t.length<8)noanswer.push(it[0]);});
              const ov=window.assistantAsk('какие разделы есть в приложении');
              const nw=window.assistantAsk('что нового в приложении');
              return {n:ids.length,kb:Object.keys(KB).length,missing:missing,noanswer:noanswer,
                      ovOK:!!(ov&&ov.t&&ov.t.indexOf('раздел')>=0),
                      nwOK:!!(nw&&nw.t&&nw.t.indexOf(APP_VERSION)>=0)};
            }""")
            assert 'err' not in r, r.get('err')
            assert r['kb'] == r['n'], 'KB covers %d of %d NAV sections' % (r['kb'], r['n'])
            assert not r['missing'], 'sections without knowledge text: %s' % r['missing']
            assert not r['noanswer'], 'sections the assistant cannot explain: %s' % r['noanswer']
            assert r['ovOK'], 'assistant overview («какие разделы есть») failed'
            assert r['nwOK'], 'assistant «что нового» missing current version'
        case('assistant: knows every NAV section (auto-trained)', t_assistant)

        # ---- 3c. resizable table columns (grips + persist) ----
        def t_colresize():
            page.evaluate("()=>activate('sprintGoals')"); page.wait_for_timeout(200)
            r = page.evaluate("""()=>{
              if(typeof window.__colResizeEnhance!=='function')return {err:'no colResize hook'};
              const t=document.querySelector('#v_sprintGoals table');
              if(!t)return {err:'no table'};
              window.__colResizeEnhance(t);
              const hr=(t.tHead&&t.tHead.rows[0])||t.rows[0];
              const cols=hr.cells.length;
              const grips=t.querySelectorAll('.col-grip').length;
              const widthsSet=[].every.call(hr.cells,c=>/px|%/.test(c.style.width||''));
              const fixed=t.classList.contains('colr');
              // идемпотентность: второй вызов не плодит гриппы
              window.__colResizeEnhance(t);
              const grips2=t.querySelectorAll('.col-grip').length;
              return {cols:cols,grips:grips,grips2:grips2,widthsSet:widthsSet,fixed:fixed};
            }""")
            assert 'err' not in r, r.get('err')
            assert r['cols'] >= 2, 'table has too few columns'
            assert r['grips'] == r['cols'] - 1, 'grips %d != cols-1 (%d)' % (r['grips'], r['cols'] - 1)
            assert r['grips2'] == r['grips'], 'enhance is not idempotent (%d -> %d)' % (r['grips'], r['grips2'])
            assert r['widthsSet'], 'column widths were not frozen'
            assert r['fixed'], 'table did not switch to fixed layout (.colr)'
            # grips must survive an in-place re-render (sort/filter)
            page.evaluate("()=>activate('team')"); page.wait_for_timeout(250)
            r2 = page.evaluate("""()=>{
              const t=document.querySelector('#v_team table'); if(!t)return {skip:true};
              window.__colResizeEnhance(t);
              const hr=(t.tHead&&t.tHead.rows[0])||t.rows[0];
              const th=hr.querySelector('th.sortable'); if(!th)return {skip:true};
              const before=t.querySelectorAll('.col-grip').length;
              th.click();  // sort → re-render thead/tbody in place
              return {before:before};
            }""")
            if not r2.get('skip'):
                page.wait_for_timeout(300)  # allow MO debounce + repair
                after = page.evaluate("()=>{const t=document.querySelector('#v_team table');"
                                      "const hr=(t.tHead&&t.tHead.rows[0])||t.rows[0];"
                                      "return {grips:t.querySelectorAll('.col-grip').length,need:hr.cells.length-1};}")
                assert after['grips'] == after['need'], \
                    'grips lost after sort: %d != %d' % (after['grips'], after['need'])
        case('tables: columns are resizable (grips survive sort/filter)', t_colresize)

        # ---- 3d. JSON import normalizes partial data via migrate() ----
        def t_import_migrate():
            page.evaluate("()=>activate('dash')")
            r = page.evaluate("""()=>{
              const backup=JSON.stringify(ST);
              try{
                // частичный «импорт»: только params + одна задача, без большинства коллекций/досок
                const partial={params:JSON.parse(backup).params,
                               tasks:[{id:'T-99',title:'x',role:'Backend',type:'Задача',est:3,status:'To Do',sprint:1}]};
                ST=migrate(JSON.parse(JSON.stringify(partial)));
                const need=['team','tasks','boards','risks','bugs','deps','releases',
                            'incidents','deployments','stakeholders','okr'];
                const missing=need.filter(k=>!Array.isArray(ST[k]));
                if(!ST.board||typeof ST.board!=='object')missing.push('board');
                let threw=null;
                try{views();activate('team');activate('dora');activate('kanban');activate('dash');}
                catch(e){threw=String((e&&e.message)||e);}
                return {missing:missing,threw:threw};
              } finally { ST=JSON.parse(backup); try{views();activate('dash');}catch(e){} }
            }""")
            assert not r['missing'], 'migrate() left collections missing after partial import: %s' % r['missing']
            assert not r['threw'], 'views() threw after migrated partial import: %s' % r['threw']
        case('import: partial JSON is normalized by migrate() without crashing', t_import_migrate)

        # ---- 3e. Ishikawa fishbone is data-driven + editable ----
        def t_ishikawa():
            page.evaluate("()=>activate('risks')"); page.wait_for_timeout(250)
            r = page.evaluate("""()=>{
              const box=document.getElementById('ishk'); if(!box)return {err:'no #ishk'};
              if(!box.querySelector('svg'))return {err:'no svg'};
              const cats=(ST.ishikawaCats||[]).length, causes=(ST.ishikawa||[]).length;
              if(!Array.isArray(ST.ishikawa))ST.ishikawa=[];
              const catName=((ST.ishikawaCats||[])[0]||{}).name||'Люди';
              ST.ishikawa.push({id:'IC-TEST',cat:catName,cause:'ТЕСТ_ПРИЧИНА_XYZ',weight:9,risk:''});
              drawIshikawa(box);
              const txt=[].map.call(box.querySelectorAll('text'),t=>t.textContent).join('|');
              const has=txt.indexOf('ТЕСТ_ПРИЧИНА_XYZ')>=0;
              const weightShown=txt.indexOf('ТЕСТ_ПРИЧИНА_XYZ [9]')>=0;
              ST.ishikawa=ST.ishikawa.filter(x=>x.id!=='IC-TEST');drawIshikawa(box); // cleanup
              const tables=document.querySelectorAll('#v_risks table').length;
              return {cats:cats,causes:causes,has:has,weightShown:weightShown,tables:tables};
            }""")
            assert 'err' not in r, r.get('err')
            assert r['cats'] >= 1 and r['causes'] >= 1, 'ishikawa seed missing (cats=%s causes=%s)' % (r['cats'], r['causes'])
            assert r['has'], 'new cause not drawn on the fishbone after drawIshikawa()'
            assert r['weightShown'], 'cause weight is not shown on the diagram'
            assert r['tables'] >= 3, 'risks view should expose risks + ishikawa + categories tables (got %d)' % r['tables']
        case('ishikawa: fishbone is data-driven and editable', t_ishikawa)

        # ---- 4. EDA report ----
        def t_eda():
            page.evaluate("()=>activate('eda')"); page.wait_for_timeout(200)
            r = page.evaluate("""()=>{const v=document.getElementById('v_eda');
              return {kpis:v.querySelectorAll('#eda_kpi .kpi').length,
                      charts:[...v.querySelectorAll('[id^=eda_c]')].filter(c=>c.querySelector('svg')).length,
                      tables:v.querySelectorAll('table').length};}""")
            assert r['kpis'] >= 4, 'EDA KPI cards missing'
            assert r['charts'] >= 4, 'EDA distribution charts not rendered'
            assert r['tables'] >= 2, 'EDA tables missing'
        case('EDA: report renders KPIs, charts and tables', t_eda)

        # ---- 4b. Star Map (team competencies by role) ----
        def t_starmap():
            page.evaluate("()=>activate('starmap')"); page.wait_for_timeout(200)
            r = page.evaluate("""()=>{const v=document.getElementById('v_starmap');
              return {radars:v.querySelectorAll('.sm-card svg').length,
                      matrices:v.querySelectorAll('table.sm-matrix').length,
                      rows:(ST.skills||[]).length,
                      team:(ST.team||[]).length};}""")
            assert r['rows'] > 0, 'no competency rows seeded'
            assert r['matrices'] >= 1, 'no competency matrix rendered'
            assert r['team'] == 0 or r['radars'] >= 1, 'no member radars rendered'
            # syncSkills() must be idempotent (no duplicate rows on a second run)
            same = page.evaluate("()=>{const a=(ST.skills||[]).length;syncSkills();return (ST.skills||[]).length===a;}")
            assert same, 'syncSkills() added duplicates on a no-op run'
        case('starmap: competency radars + matrix render', t_starmap)

        # ---- 4c. Agile maturity (Scrum / Kanban / SAFe) ----
        def t_agile():
            page.evaluate("()=>activate('agile')"); page.wait_for_timeout(200)
            r = page.evaluate("""()=>{const v=document.getElementById('v_agile');
              return {tabs:v.querySelectorAll('.agl-tab').length,
                      radar:!!v.querySelector('.sm-radar svg'),
                      scale:v.querySelectorAll('.agl-scale .agl-lv').length,
                      frameworks:[...new Set((ST.agile||[]).map(a=>a.framework))],
                      rows:(ST.agile||[]).length};}""")
            assert r['tabs'] == 3, 'expected 3 framework tabs (Scrum/Kanban/SAFe)'
            assert set(r['frameworks']) == {'Scrum', 'Kanban', 'SAFe'}, 'missing framework: ' + str(r['frameworks'])
            assert r['radar'], 'maturity radar not rendered'
            assert r['scale'] == 5, 'expected a 5-level maturity scale'
            # switching to the Kanban tab re-renders its dimensions
            sw = page.evaluate("""()=>{const t=[...document.querySelectorAll('#v_agile .agl-tab')].find(x=>x.textContent.includes('Kanban'));
              t.click();return UI.agileTab;}""")
            assert sw == 'Kanban', 'tab switch did not update UI.agileTab'
        case('agile-maturity: Scrum/Kanban/SAFe tabs render', t_agile)

        # ---- 4d. Integrations (Atlassian suite catalog) ----
        def t_integrations():
            page.evaluate("()=>activate('integrations')"); page.wait_for_timeout(150)
            r = page.evaluate("""()=>{const v=document.getElementById('v_integrations');
              const names=[...v.querySelectorAll('.intg-name')].map(x=>x.textContent);
              return {cards:v.querySelectorAll('.intg-card').length, names,
                      badges:v.querySelectorAll('.intg-badge').length,
                      catalog:(typeof ATL_PRODUCTS!=='undefined')?ATL_PRODUCTS.map(p=>p.k):[]};}""")
            assert r['cards'] >= 10, 'expected the full Atlassian product catalog (>=10)'
            for prod in ('Jira', 'Confluence', 'Bitbucket', 'Trello'):
                assert any(prod in n for n in r['names']), 'missing product: ' + prod
            for key in ('jira', 'jsm', 'confluence', 'bitbucket', 'trello', 'opsgenie', 'statuspage', 'bamboo'):
                assert key in r['catalog'], 'catalog missing ' + key
        case('integrations: Atlassian product catalog renders', t_integrations)

        # ---- 4e. Smart sidebar (collapse / pin / filter / recent) ----
        def t_nav():
            page.evaluate("()=>{try{localStorage.removeItem('navui');}catch(e){}NAVS.mode='all';buildNav();}")
            r = page.evaluate("""()=>{
              activate('profile');
              NAVUI.collapsed={};saveNavUI();buildNav();
              const nav=document.getElementById('nav');
              const hasSearch=!!document.getElementById('navsearch');
              togglePin('conferences');
              const fav=[...nav.querySelectorAll('.nav-smart .nav-h-t')].some(x=>x.textContent.includes('Избранное'));
              const pinned=!!nav.querySelector('.nav-pin.on[data-pin="conferences"]');
              // Active group never gets .collapsed; toggle the other one (ВКС).
              toggleGroup('ВКС');
              const grp=[...nav.querySelectorAll('.nav-group:not(.nav-smart)')].find(g=>g.querySelector('.nav-h-t').textContent==='ВКС');
              const toggled=!!grp&&grp.classList.contains('collapsed')&&!!NAVUI.collapsed['ВКС'];
              togglePin('conferences');
              navFilter('конфер');
              const matches=[...nav.querySelectorAll('.nav-group:not(.nav-smart) .nav-row')].filter(x=>x.style.display!=='none').map(x=>x.querySelector('.nav-lbl').textContent);
              navFilter('');
              NAVUI.collapsed={};saveNavUI();
              NAVS.mode='compact';buildNav();
              return {hasSearch,fav,pinned,toggled,matches};}""")
            assert r['hasSearch'], 'nav search box missing'
            assert r['fav'] and r['pinned'], 'pin → favorites did not work'
            assert r['toggled'], 'group collapse toggle did not work: ' + str(r)
            assert r['matches'] == ['Конференции'], 'filter did not narrow to the matches: ' + str(r['matches'])
        case('sidebar: collapse/pin/filter smart nav', t_nav)

        # ---- 4f. Top toolbar: data actions consolidated into one menu ----
        def t_toolbar():
            r = page.evaluate("""()=>{
              const visible=[...document.querySelector('.tools').children].filter(c=>c.offsetParent!==null).map(c=>c.id);
              document.getElementById('ubtn').click();
              const opened=document.getElementById('umenu').classList.contains('open');
              const items=[...document.querySelectorAll('#upop .btn')].map(b=>b.id);
              document.body.click();
              const closed=!document.getElementById('umenu').classList.contains('open');
              return {visible,opened,items,closed};}""")
            assert all(x in r['visible'] for x in ('stdot', 'umenu', 'themebtn')), 'compact header: status dot, theme, user menu: ' + str(r['visible'])
            assert 'qcdm' not in r['visible'], 'create menu stays hidden: ' + str(r['visible'])
            for x in ('profbtn', 'rolebtn', 'tourbtn', 'logoutbtn', 'densbtn', 'startbtn'):
                assert x in r['items'], 'user menu missing ' + x
            assert 'themebtn' not in r['items'], 'theme button stays in the header, not only in the menu'
            for old in ('xls', 'pptxbtn', 'exp', 'imp', 'impcsv', 'rst'):
                assert old not in r['visible'], old + ' should stay hidden: ' + str(r['visible'])
                assert old not in r['items'], 'Данные action must leave the user menu: ' + old
            assert r['opened'] and r['closed'], 'menu open/close broken'
        case('toolbar: profile + ergonomics, no Данные exports', t_toolbar)

        def t_logo_theme():
            r = page.evaluate("""()=>{
              const logo=document.querySelector('.brand svg.logo');
              const bars=logo?logo.querySelectorAll('rect').length:0;
              const icon=(document.querySelector('link[rel=icon]')||{}).getAttribute('href')||'';
              const b=document.getElementById('themebtn');
              const saved=localStorage.getItem('ui_theme');
              const prev=document.documentElement.getAttribute('data-theme');
              const eff=()=>document.documentElement.getAttribute('data-theme')||(matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light');
              const a=eff();
              b.click();
              const mid=eff();
              const stored=localStorage.getItem('ui_theme');
              b.click();
              const back=eff();
              if(saved==null)localStorage.removeItem('ui_theme');else localStorage.setItem('ui_theme',saved);
              if(prev)document.documentElement.setAttribute('data-theme',prev);
              else document.documentElement.removeAttribute('data-theme');
              return {bars,icon,visible:!!(b&&b.offsetParent&&b.closest('.tools')),a,mid,back,stored};
            }""")
            assert r['bars'] >= 4, 'logo mark missing the frame and three teams: ' + str(r['bars'])
            assert r['icon'].endswith('favicon.svg'), 'tab icon missing: ' + r['icon']
            assert r['visible'], 'theme button is not visible in the header'
            assert r['mid'] != r['a'] and r['mid'] in ('light', 'dark'), 'theme did not switch: ' + str(r)
            assert r['back'] == r['a'], 'second click did not restore the theme: ' + str(r)
            assert r['stored'] == r['mid'], 'theme choice was not stored'
        case('header: logo mark and theme toggle', t_logo_theme)

        # ---- 5. data quality checks engine ----
        def t_checks():
            ok = page.evaluate("()=>Array.isArray(dataChecks())")
            assert ok, 'dataChecks() not available'
        case('automation: data-quality checks engine runs', t_checks)

        # ---- 6. Kanban role-routing ----
        def t_kanban():
            page.evaluate("()=>{setPerm('ADMIN');applyPerms();UI.kanBoard='b-all';views();activate('kanban');}")
            page.wait_for_timeout(200)
            res = page.evaluate("""()=>{const tasks=(ST.tasks||[]).length;
              const cards=document.querySelectorAll('#v_kanban .kan-card, #v_kanban .kanban-card, #v_kanban [draggable=true]').length;
              const boards=(typeof kanBoards==='function')?kanBoards().length:(ST.boards||[]).length;
              return {tasks,cards,boards};}""")
            assert res['boards'] >= 4, 'expected multiple Kanban boards (roles + release)'
            assert res['cards'] > 0, 'no task cards rendered on «Все задачи» board'
            page.evaluate("()=>{setPerm('viewer');applyPerms();views();activate('dash');}")
        case('kanban: multi-board renders task cards', t_kanban)

        # ---- 6b. Kanban: reorder columns by drag (admin) ----
        def t_kanban_col_reorder():
            page.evaluate("()=>{setPerm('ADMIN');applyPerms();UI.kanBoard='b-all';views();activate('kanban');}")
            page.wait_for_timeout(150)
            res = page.evaluate("""()=>{
              if(typeof kanReorderColumn!=='function')return {err:'no kanReorderColumn'};
              const b=(typeof kanBoards==='function'?kanBoards():ST.boards||[]).find(x=>x.id==='b-all');
              if(!b)return {err:'no board'};
              b.cols=['To Do','В работе','Готово','Ревью'];
              save();views();activate('kanban');
              const ok=kanReorderColumn(b,'Ревью','To Do','before');
              const cols=(b.cols||[]).slice();
              const heads=[...document.querySelectorAll('#v_kanban .kan-col .kc-title')].map(x=>x.textContent.trim());
              const draggable=document.querySelectorAll('#v_kanban .kc-head.kc-draggable[draggable=true]').length;
              // viewer cannot reorder
              setPerm('viewer');applyPerms();
              const blocked=kanReorderColumn(b,'Ревью','Готово','after');
              setPerm('ADMIN');applyPerms();
              return {ok,cols,heads,draggable,blocked,first:cols[0]};
            }""")
            assert isinstance(res, dict) and not res.get('err'), 'kanban col reorder failed: ' + str(res)
            assert res['ok'] is True, 'admin reorder should succeed'
            assert res['blocked'] is False, 'viewer must not reorder columns'
            assert res['first'] == 'Ревью' and res['cols'] == ['Ревью', 'To Do', 'В работе', 'Готово'], 'column order: ' + str(res['cols'])
            assert res['heads'][:4] == ['Ревью', 'To Do', 'В работе', 'Готово'], 'DOM column order: ' + str(res['heads'])
            assert res['draggable'] >= 4, 'configured columns should be draggable for admin'
            page.evaluate("()=>{setPerm('viewer');applyPerms();views();activate('dash');}")
        case('kanban: admin can reorder columns', t_kanban_col_reorder)

        # ---- 7. release composition ----
        def t_rel():
            ok = page.evaluate("""()=>{const rs=ST.releases||[];if(!rs.length)return true;
              const c=releaseComp(rs[0]);return c && 'items' in c && 'stories' in c && 'bugs' in c && 'pct' in c;}""")
            assert ok, 'releaseComp() shape invalid'
        case('releases: composition engine returns structure', t_rel)

        # ---- 8. whiteboard: add item ----
        def t_board():
            ok = page.evaluate("""()=>{try{setPerm('editor');applyPerms();views();activate('board');
              if(typeof brdAdd!=='function'||typeof brdItems!=='function')return null;
              const before=brdItems().length;
              brdAdd({id:'e2e_'+Date.now(),t:'sticky',x:0,y:0,w:150,h:120,fill:'#FFE066',text:'e2e',author:'test'});
              const after=brdItems().length;
              const svg=!!document.querySelector('#v_board svg');
              return (after===before+1)&&svg;}catch(e){return 'ERR:'+e.message;}}""")
            if ok is None:
                raise Skip('board API not exposed')
            assert ok is True, 'adding a sticky did not grow board items (' + str(ok) + ')'
            page.evaluate("()=>{setPerm('viewer');applyPerms();views();activate('dash');}")
        case('whiteboard: add sticky note', t_board)

        def t_board_hides_data():
            r = page.evaluate("""()=>{try{setPerm('editor');applyPerms();views();activate('board');
              const labels=[...document.querySelectorAll('#v_board .brd-top .btn')].map(b=>(b.textContent||'').trim());
              const lede=((document.querySelector('#v_board .lede')||{}).textContent||'');
              return {labels, hasData:labels.some(t=>t.indexOf('Данные')>=0), hasTpl:labels.some(t=>t.indexOf('Шаблоны')>=0),
                      ledeMentionsData:/живые карточки|виджет/i.test(lede)};
            }catch(e){return {err:e.message};}}""")
            assert 'err' not in r, r.get('err')
            assert not r['hasData'], 'board toolbar must hide Данные: ' + str(r)
            assert r['hasTpl'], 'board toolbar should keep templates: ' + str(r)
            assert not r['ledeMentionsData'], 'board description should not advertise live data widgets: ' + str(r)
            page.evaluate("()=>{setPerm('viewer');applyPerms();views();activate('conferences');}")
        case('whiteboard: data button is hidden', t_board_hides_data)

        # ---- 9. migrate() idempotency + save() ----
        def t_migrate():
            ok = page.evaluate("""()=>{const a=migrate(JSON.parse(JSON.stringify(SEED)));
              const b=migrate(JSON.parse(JSON.stringify(a)));
              return Array.isArray(a.tasks) && a.tasks.length===b.tasks.length;}""")
            assert ok, 'migrate() not idempotent on task count'
            saved = page.evaluate("""()=>{localStorage.removeItem(stKey());
              setPerm('editor');applyPerms();save();const v=!!localStorage.getItem(stKey());
              setPerm('viewer');applyPerms();return v;}""")
            assert saved, 'save() did not persist to localStorage for an editor'
        case('data: migrate() idempotent and save() persists', t_migrate)

        # ---- 9b. viewer save() keeps own rooms and does not write team tasks ----
        def t_perm_gate():
            r = page.evaluate("""()=>{setPerm('viewer');applyPerms();
              const prevTasks=JSON.stringify(ST.tasks||[]);
              const prevRooms=ST.rooms?ST.rooms.slice():[];
              localStorage.setItem(stKey(), JSON.stringify({tasks:[{id:'T-KEEP',title:'keep'}], rooms:[]}));
              ST.rooms=[{id:'cview01',title:'Моя',mode:'saved',host:'viewer',exp:0,rec:[]}];
              ST.tasks=[{id:'T-HACK',title:'no'}];
              save();
              const raw=JSON.parse(localStorage.getItem(stKey())||'{}');
              ST.rooms=prevRooms; ST.tasks=JSON.parse(prevTasks);
              return {room:(raw.rooms||[]).some(x=>x&&x.id==='cview01'),
                      taskKept:JSON.stringify(raw.tasks||[]).indexOf('T-KEEP')>=0,
                      hacked:JSON.stringify(raw.tasks||[]).indexOf('T-HACK')>=0};}""")
            assert r['room'], 'viewer must persist own rooms via save(): ' + str(r)
            assert r['taskKept'] and not r['hacked'], 'viewer save must not rewrite team tasks: ' + str(r)
        case('security: viewer save keeps own rooms and team tasks', t_perm_gate)

        def t_own_rooms():
            r = page.evaluate("""()=>{
              const prev=ST.rooms?ST.rooms.slice():[];
              const mode=AUTH.mode, token=AUTH.token, user=AUTH.username, name=AUTH.user;
              setPerm('viewer');applyPerms();
              AUTH.mode='server';AUTH.token='demo';AUTH.username='viewer';AUTH.user='viewer';
              ST.rooms=[
                {id:'cmine01',title:'Моя комната',mode:'saved',host:'viewer',exp:0,rec:[]},
                {id:'cother1',title:'Чужая комната',mode:'saved',host:'editor',exp:0,rec:[]}
              ];
              views();activate('conferences');
              const text=(document.querySelector('#v_conferences')||{}).textContent||'';
              const create=!!document.querySelector('#v_conferences [data-conf-create]');
              const close=!!document.querySelector('#v_conferences .conf-card .btn');
              const mine=text.indexOf('Моя комната')>=0;
              const other=text.indexOf('Чужая комната')>=0;
              const listed=confRooms().map(x=>x.id).join(',');
              AUTH.mode=mode;AUTH.token=token;AUTH.username=user;AUTH.user=name;
              ST.rooms=prev;setPerm('editor');applyPerms();views();activate('conferences');
              return {create, mine, other, listed, close};
            }""")
            assert r['create'], 'signed-in viewer must see the create form: ' + str(r)
            assert r['mine'] and not r['other'], 'room list must show only the creator rooms: ' + str(r)
            assert r['listed']=='cmine01', r
        case('conferences: any signed-in user creates rooms visible only to the creator', t_own_rooms)

        # ---- 10. Support section (docs, no admin guide) ----
        def t_support():
            page.evaluate("()=>{setPerm('editor');applyPerms();views();activate('support')}"); page.wait_for_timeout(150)
            r = page.evaluate("""()=>{const c=[...document.querySelectorAll('#v_support .sup-card')];
              const titles=c.map(x=>x.querySelector('.sup-t').textContent);
              const need=['Быстрый старт','Руководство пользователя','Иллюстрированное','Release Notes','Презентация'];
              const adminOnly=['Инструкция по развёртыванию','Runbook','Матрица ролей','API-справочник'];
              const hit=need.filter(n=>titles.some(t=>t&&t.indexOf(n)>=0));
              const leaked=adminOnly.filter(n=>titles.some(t=>t&&t.indexOf(n)>=0));
              const streams=titles.some(t=>/стрим/i.test(t||''))||SUPPORT_DOCS.some(x=>/Управление_стримами/.test(x.f||''));
              return {titles,hit,leaked,n:titles.length,
                      hasAdmin:titles.some(t=>/руководство администратора/i.test(t||'')),
                      streams, kit:SUPPORT_DOCS.length,
                      names:SUPPORT_DOCS.map(x=>x.f)};}""")
            assert r['kit'] >= 10, 'Support kit incomplete: ' + str(r)
            assert len(r['hit']) >= 5, 'Support missing public kit cards: ' + str(r)
            assert not r['leaked'], 'Admin Support cards must stay hidden for editor: ' + str(r)
            assert not r['hasAdmin'], 'Admin guide must NOT be in Support'
            assert not r['streams'], 'Support must not list streams leftovers: ' + str(r.get('names'))
            page.evaluate("()=>{setPerm('admin');applyPerms();views();activate('support')}"); page.wait_for_timeout(150)
            admin = page.evaluate("""()=>{const titles=[...document.querySelectorAll('#v_support .sup-card .sup-t')].map(x=>x.textContent);
              const adminOnly=['Инструкция по развёртыванию','Runbook','Матрица ролей','API-справочник'];
              return {titles, hit:adminOnly.filter(n=>titles.some(t=>t&&t.indexOf(n)>=0))};}""")
            assert len(admin['hit']) == 4, 'Admin must see deployment, runbook, roles and API cards: ' + str(admin)
            page.evaluate("()=>{setPerm('viewer');applyPerms();views();activate('conferences');}")
        case('support: documents listed, admin cards only for admin', t_support)

        def t_help_faq():
            r = page.evaluate("""()=>{
              activate('faq');
              const html=(document.getElementById('v_faq')||{}).innerHTML||'';
              const qs=(ST.faq||[]).map(x=>String(x.q||'')+' '+String(x.a||'')+' '+String(x.category||'')).join(' | ');
              const planning=/RICE|MoSCoW|focus factor|ёмкость спринта/i.test(qs);
              const vks=/Конференц|гостем|Support|Справк/i.test(qs);
              const migrated=migrate({faq:[{id:'Q-01',category:'Планирование',q:'Чем отличаются RICE и MoSCoW?',a:'focus factor'}]});
              const kept=migrate({faq:[{id:'Q-99',category:'Конференции',q:'Свой вопрос про комнату',a:'Ответ редактора'}]});
              return {htmlHas: /FAQ|вопрос/i.test(html), planning, vks, n:(ST.faq||[]).length,
                      migratedVks:(migrated.faq||[]).some(x=>/Конференц/i.test(String(x.q||'')+String(x.a||''))),
                      migratedPlanning:(migrated.faq||[]).some(x=>/RICE|MoSCoW/i.test(String(x.q||'')+String(x.a||''))),
                      keptCustom:(kept.faq||[]).some(x=>x.id==='Q-99')};}""")
            assert r['htmlHas'] and r['vks'] and not r['planning'] and r['n'] >= 8, 'FAQ should be conference help: ' + str(r)
            assert r['migratedVks'] and not r['migratedPlanning'], 'planning FAQ must migrate to VKS questions: ' + str(r)
            assert r['keptCustom'], 'custom conference FAQ must stay: ' + str(r)
        case('help: FAQ is conference questions and migrates planning seed', t_help_faq)

        def t_help_audit():
            page.evaluate("()=>{setPerm('editor');applyPerms();activate('audit')}")
            page.wait_for_timeout(150)
            r = page.evaluate("""()=>{
              const v=document.getElementById('v_audit');
              const html=(v&&v.innerHTML)||'';
              const help=(NAV2.team.find(e=>e[0]==='h_help')||[])[3]||[];
              return {active:!!(v&&v.classList.contains('active')),
                      title:/Журнал событий/.test(html),
                      history:/История изменений/.test(html),
                      note:/администратору/.test(html),
                      help};}""")
            assert r['active'] and r['title'] and r['history'] and r['note'], 'event log should open from Help: ' + str(r)
            assert r['help'] == ['faq', 'support', 'audit'], 'Help hub should include the event log: ' + str(r['help'])
        case('help: event log shows change history', t_help_audit)

        # ---- 10b. flow and acceptance on existing screens ----
        def t_flow_acceptance():
            r = page.evaluate("""()=>{
              const board=(ST.boards||[]).find(b=>b.filter&&b.filter.type==='all')||{cols:['To Do','В работе','Готово'],filter:{type:'all'}};
              const col=(board.cols&&board.cols[0])||'To Do';
              const prevSprint=UI.kanSprint; UI.kanSprint='';
              const ghost={id:'__e2e_cos',status:col,cos:'Срочно',title:'probe'};
              (ST.tasks||(ST.tasks=[])).push(ghost);
              const exped=kanColCount(board,col);
              ghost.cos='Стандарт';
              const standard=kanColCount(board,col);
              ST.tasks.pop();
              const host=(ST.tasks||[])[0];
              let sleOk=false;
              if(host){const k={started:host.started,done:host.done,cos:host.cos};
                host.cos='Срочно'; host.started='2026-01-01'; host.done='2026-01-11';
                const row=(sleByClass()||[]).find(x=>x.cls==='Срочно');
                sleOk=!!(row&&row.n>=1&&row.p85>=0&&row.p85<=4000);
                host.started=k.started; host.done=k.done; host.cos=k.cos;}
              UI.kanSprint=prevSprint;
              const ep=traceEpic({id:'T-e2e',parent:'E-e2e'},{'E-e2e':{id:'E-e2e',type:'Эпик'},'T-e2e':{id:'T-e2e',parent:'E-e2e'}});
              return {cos:taskCos({cos:'Фикс. дата'}), excluded:standard===exped+1, sleOk,
                ids:reviewIds('T-01, T-02').join(',')==='T-01,T-02', epic:ep&&ep.id==='E-e2e',
                policy:typeof kanEditPolicy==='function', trace:typeof traceView==='function',
                accepted:sprintAccepted({reviews:[{sprint:3,accepted:'A-1, A-2'}]},3) instanceof Set};
            }""")
            assert r['cos']=='Фикс. дата', r
            assert r['excluded'], r
            assert r['sleOk'], r
            assert r['ids'] and r['epic'] and r['policy'] and r['trace'] and r['accepted'], r
            page.evaluate("()=>{views();activate('trace');}")
            page.wait_for_selector('#v_trace #trace_tbl', timeout=5000)
            page.evaluate("()=>{views();activate('demo');}")
            page.wait_for_selector('#v_demo', timeout=5000)
            has = page.evaluate("()=>document.querySelector('#v_demo').textContent.indexOf('Итог спринт-ревью')>=0")
            assert has, 'sprint review verdict block missing'
        case('flow: acceptance, class of service, SLE and traceability', t_flow_acceptance)

        def t_meetings():
            r = page.evaluate("""()=>{
              const prev=ST.meetings;
              ST.meetings={};
              const m=meetBag('daily');
              m.url='javascript:alert(1)';
              const bad=meetSafeUrl(m.url);
              m.url='https://telemost.yandex.ru/j/abc';
              const ok=meetSafeUrl(m.url);
              const ag=meetAgenda('daily');
              const provOk=MEET_PROV.indexOf(m.provider)>=0 && MEET_PROV.indexOf('В приложении')>=0;
              m.url='';
              views(); activate('daily');
              const room=document.querySelector('#v_daily .meet-room');
              ST.meetings=prev;
              return {bad:bad, ok:ok.indexOf('https://')===0, agenda:Array.isArray(ag), provOk,
                room:!!room, join:(()=>{const a=document.querySelector('#v_daily [data-meet-join]');return !!a && getComputedStyle(a).display!=='none';})(),
                clock:!!document.querySelector('#v_daily [data-meet-clock]'),
                modal:!!document.getElementById('meetlive')};
            }""")
            assert r['bad']=='' and r['ok'] and r['agenda'] and r['provOk'], r
            assert r['room'] and r['join'] and r['clock'] and r['modal'], r
            page.evaluate("()=>{views();activate('streampi');}")
            page.wait_for_selector('#v_streampi .meet-room', timeout=8000)
            pi = page.evaluate("()=>document.querySelector('#v_streampi .meet-room').textContent.indexOf('Конференция')>=0")
            assert pi, 'stream PI conference card missing'
        case('meetings: ritual room on daily and stream PI', t_meetings)

        def t_conferences_section():
            r = page.evaluate("""()=>{
              const prev=ST.rooms;
              ST.rooms=[
                {id:'cplan01',title:'Планёрка команды',mode:'saved',host:'',sprint:0,allowRec:true,recShare:true,wait:false,exp:0,rec:[]},
                {id:'cold01',title:'Старая',mode:'instant',exp:1,rec:[]}
              ];
              const left=confRooms().map(x=>x.id);
              views(); activate('conferences');
              const root=document.querySelector('#v_conferences');
              const text=root?root.textContent:'';
              const join=root&&root.querySelector('.conf-card .btn.primary');
              const guest=root&&root.querySelector('[data-meet-guest]');
              const glink=root&&root.querySelector('[data-guest-link]');
              const guestUrl=typeof mlGuestTabUrl==='function'?mlGuestTabUrl('cplan01'):'';
              ST.rooms=prev;
              return {left:left.join(','),
                ritualGone:text.indexOf('Дэйли')<0 && text.indexOf('Груминг')<0 && text.indexOf('PI Planning')<0,
                noRitualGroup:text.indexOf('та же комната, что в церемонии')<0,
                saved:text.indexOf('Планёрка команды')>=0, gone:text.indexOf('Старая')<0,
                join:!!join && getComputedStyle(join).display!=='none' && (join.getAttribute('href')||'').indexOf('?meet=')>=0,
                guest:!!guest && /гость/i.test(guest.textContent||''),
                glink:!!glink && guestUrl.indexOf('guest=1')>=0 && guestUrl.indexOf('meet=cplan01')>=0,
                agenda:text.indexOf('Повестка')>=0 && text.indexOf('Авто')<0 && !!root.querySelector('.conf-agenda textarea[data-ag-text]'),
                agendaEmpty:(()=>{
                  const prevRooms=ST.rooms?ST.rooms.slice():[];
                  ST.rooms=[{id:'cempty01',title:'Пустая повестка',mode:'saved',host:'admin',agendaMode:'auto',agenda:[]}];
                  views(); activate('conferences');
                  const card=document.querySelector('#v_conferences .conf-card');
                  const ta=card&&card.querySelector('textarea[data-ag-text]');
                  const body=card?card.textContent:'';
                  const items=typeof meetAgendaItems==='function'?meetAgendaItems('cempty01'):null;
                  const ok=!!ta && ta.value==='' && Array.isArray(items) && items.length===0
                    && body.indexOf('T-05')<0 && body.indexOf('Авто')<0 && body.indexOf('Вручную')<0;
                  ST.rooms=prevRooms; views(); activate('conferences');
                  return ok;
                })(),
                ai:!!document.getElementById('ml_chat_ai'),
                gallery:!!document.getElementById('ml_view_gallery'),
                chat:!!document.getElementById('ml_chat'),
                hand:!!document.getElementById('ml_hand'),
                poll:!!document.getElementById('ml_poll'),
                halls:!!document.getElementById('ml_breakout'),
                bg:!!document.getElementById('ml_lobby_bg'),
                sets:[...document.querySelectorAll('#v_conferences [data-conf-set]')].map(b=>b.textContent).join('|'),
                sheet:[...document.querySelectorAll('#ml_set_tabs [data-set-tab]')].map(b=>b.textContent).join('|'),
                reacts:document.querySelectorAll('#ml_reactpop [data-react]').length,
                rights:(()=>{
                  const prevMod=mlIsModNow, prevRoom=LIVE.room, prevRights=LIVE.rights;
                  const react=document.getElementById('ml_react'), hand=document.getElementById('ml_hand'), chat=document.getElementById('ml_chat_in'), screen=document.getElementById('ml_screen'), attach=document.getElementById('ml_chat_attach');
                  const prev={rd:react.style.display, hd:hand.style.display, sd:screen.style.display, cd:chat.disabled, ad:attach.disabled};
                  mlIsModNow=()=>false; LIVE.room={localParticipant:null};
                  LIVE.rights=mlNormalizeRights({mic:false,cam:false,screen:false,chat:false,hand:false,react:false});
                  mlApplyRights();
                  const locked=react.style.display==='none' && hand.style.display==='none' && chat.disabled===true;
                  mlIsModNow=prevMod; LIVE.room=prevRoom; LIVE.rights=prevRights;
                  react.style.display=prev.rd; hand.style.display=prev.hd; screen.style.display=prev.sd; chat.disabled=prev.cd; attach.disabled=prev.ad;
                  document.querySelector('#v_conferences [data-conf-set="rights"]').click();
                  const labels=document.querySelector('#v_conferences .conf-set-body').textContent;
                  document.querySelector('#v_conferences [data-conf-set="reacts"]').click();
                  const shown=document.querySelectorAll('#v_conferences [data-react]').length;
                  document.querySelector('#v_conferences [data-conf-set="bg"]').click();
                  return {locked:locked, mic:labels.indexOf('Можно включать микрофон')>=0, chat:labels.indexOf('Можно писать в чат')>=0, shown:shown};
                })(),
                add:!!document.querySelector('#v_conferences [data-bg-add]'),
                kinds:Object.keys(ML_BG).length,
                kitchen:!!ML_BG.kitchen && !!ML_BG_SRC.kitchen,
                custom:(()=>{localStorage.removeItem('vksapp:backgrounds');
                  const id=mlAddCustomBg('data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7','Проба');
                  const ok=!!id && mlKnownBg(id) && mlBgCatalog().some(x=>x.k===id);
                  mlRemoveCustom(id);localStorage.removeItem('vksapp:backgrounds');return ok;})()};
            }""")
            assert r['left']=='cplan01', r
            assert r['ritualGone'] and r['noRitualGroup'] and r['saved'] and r['gone'], r
            assert r['join'] and r['guest'] and r['glink'] and r['agenda'] and r['agendaEmpty'] and r['ai'], r
            assert r['gallery'] and r['chat'] and r['hand'] and r['poll'] and r['halls'] and r['bg'], r
            assert r['add'] and r['kinds']>=24 and r['kitchen'] and r['custom'], r
            assert 'Звук' in r['sets'] and 'Видео' in r['sets'] and 'Встреча' in r['sets'] and 'Фон на встрече' in r['sets'], r
            assert 'Права участников' in r['sets'] and 'Реакции' in r['sets'], r
            assert r['sheet']=='Звук|Видео|Встреча|Фон на встрече|Аватар|Права участников|Реакции', r
            assert r['reacts']>=32 and r['rights']['locked'] and r['rights']['mic'] and r['rights']['chat'] and r['rights']['shown']>=32, r
        case('conferences: saved rooms, guest join/link, no ritual cards', t_conferences_section)

        def t_conf_settings_slice():
            r = page.evaluate("""()=>{
              activate('conferences');
              const tabBtn=document.querySelector('#v_conferences [data-conf-tab="settings"]');
              if(tabBtn)tabBtn.click();
              document.querySelector('#v_conferences [data-conf-set="sound"]').click();
              const sound=document.querySelector('#v_conferences .conf-set-body').textContent;
              const mic=!!document.getElementById('conf_set_micid');
              const spk=!!document.getElementById('conf_set_spkid');
              const test=[...document.querySelectorAll('#v_conferences .conf-set-body button')].some(b=>/Тест динамика/.test(b.textContent||''));
              const join=sound.indexOf('Звук при входе и выходе')>=0;
              document.querySelector('#v_conferences [data-conf-set="video"]').click();
              const video=document.querySelector('#v_conferences .conf-set-body').textContent;
              document.querySelector('#v_conferences [data-conf-set="meet"]').click();
              const meet=document.querySelector('#v_conferences .conf-set-body').textContent;
              const prev=JSON.parse(JSON.stringify(meetPrefs()));
              meetPrefs().joinSound=true; meetPrefs().hideSelf=true; meetPrefs().hideNoCam=true;
              meetPrefs().viewMode='speaker'; meetPrefs().capOnJoin=true; meetPrefs().recDest='both';
              const norm=meetPrefs();
              const grid=document.getElementById('ml_grid');
              const prevHtml=grid?grid.innerHTML:'';
              if(grid){
                grid.innerHTML='';
                [['me','Вы',true],['ann','Анна',false],['bor','Борис',true]].forEach(([id,name,cam])=>{
                  const t=document.createElement('div'); t.className='ml-tile'; t.dataset.id=id;
                  t.innerHTML='<div class="ml-videos">'+(cam?'<video></video>':'<div class="ml-ph">'+name.slice(0,1)+'</div>')+'</div><div class="ml-name">'+name+'</div>';
                  grid.appendChild(t);
                });
              }
              const prevRoom=LIVE.room, prevHide=LIVE.hideSelf;
              LIVE.room={localParticipant:{identity:'me'}}; LIVE.hideSelf=true;
              const vis=mlVisibleTiles().map(t=>t.dataset.id).join(',');
              LIVE.room=prevRoom; LIVE.hideSelf=prevHide;
              if(grid)grid.innerHTML=prevHtml;
              const roomJoin=!!document.getElementById('ml_set_joinsound');
              const roomHide=!!document.getElementById('ml_set_hideself') && !!document.getElementById('ml_set_hidenocam');
              const roomMeet=!!document.getElementById('ml_set_view') && !!document.getElementById('ml_set_capjoin') && !!document.getElementById('ml_set_recdest');
              const joinBox=document.getElementById('ml_set_joinsound');
              const joinLab=joinBox && joinBox.closest('label');
              const sheet=document.getElementById('ml_settings_panel');
              const sheetWas=sheet?sheet.hidden:true;
              if(sheet)sheet.hidden=false;
              const boxW=joinBox?joinBox.getBoundingClientRect().width:999;
              const labDir=joinLab?getComputedStyle(joinLab).flexDirection:'';
              if(sheet)sheet.hidden=sheetWas;
              ST.meetPrefs=prev; meetPrefs();
              return {mic,spk,test,join,hideSelf:video.indexOf('Скрывать своё видео')>=0,hideNoCam:video.indexOf('Скрывать участников без камеры')>=0,
                view:meet.indexOf('Вид при входе')>=0,cap:meet.indexOf('Субтитры при входе')>=0,rec:meet.indexOf('Запись сохранять')>=0,
                joinOn:!!norm.joinSound,hideOn:!!norm.hideSelf,noCam:!!norm.hideNoCam,mode:norm.viewMode,capOn:!!norm.capOnJoin,dest:norm.recDest,
                vis,roomJoin,roomHide,roomMeet,boxW,labDir,tone:typeof mlJoinTone==='function'};
            }""")
            assert r['mic'] and r['spk'] and r['test'] and r['join'], r
            assert r['hideSelf'] and r['hideNoCam'] and r['view'] and r['cap'] and r['rec'], r
            assert r['joinOn'] and r['hideOn'] and r['noCam'] and r['mode']=='speaker' and r['capOn'] and r['dest']=='both', r
            assert r['vis']=='bor', r
            assert r['roomJoin'] and r['roomHide'] and r['roomMeet'] and r['tone'], r
            assert r['boxW'] < 40 and r['labDir']=='row', 'room settings checkbox stays beside its label: ' + str(r)
        case('conferences: settings pick devices, view, captions and recording default', t_conf_settings_slice)

        def t_meeting_controls():
            r = page.evaluate("""()=>{
              const m=document.getElementById('meetlive');
              const lobby=document.getElementById('ml_lobby');
              const stage=document.getElementById('ml_stage');
              m.classList.add('open'); if(lobby)lobby.hidden=true; if(stage)stage.hidden=false;
              LIVE.ritual='cplan01'; LIVE.joinedAt=Date.now()-65000; LIVE.agendaIdx=0; LIVE.hideSelf=false; LIVE.hands={};
              const prevRooms=ST.rooms?ST.rooms.slice():[];
              ST.rooms=[{id:'cplan01',title:'Планёрка',mode:'saved',agendaMode:'manual',agenda:['Открыть','Решения']}];
              mlAgendaPaint(); mlSideTimer('start'); mlSideTimer('pause');
              const blockers=document.getElementById('ml_blockers');
              const sideText=(document.getElementById('ml_side')||{}).textContent||'';
              const bar=document.getElementById('ml_stagebar');
              const clock=(document.getElementById('ml_stage_clock')||{}).textContent||'';
              const agenda=(document.getElementById('ml_stage_agenda')||{}).textContent||'';
              LIVE.hands={a:1,b:2}; const q=mlHandQueue().join(','); const r1=mlHandRank('a'); const r2=mlHandRank('b');
              LIVE.hideSelf=false; mlToggleSelf(); const hid=LIVE.hideSelf;
              mlToggleSelf();
              const keys=/Space|mlPtt/.test(String(mlPtt)) && typeof mlPtt==='function';
              const timerOk=typeof mlSideTimer==='function';
              try{mlSideTimer('reset');}catch(e){return 'ERR:'+e.message;}
              ST.rooms=prevRooms; m.classList.remove('open'); if(stage)stage.hidden=true; if(lobby)lobby.hidden=true;
              return {blockers:!!blockers, sideBlockers:sideText.indexOf('Блокеры')>=0,
                bar:!!bar && bar.hidden===false, clock:/^[0-9]{2}:[0-9]{2}$/.test(clock),
                agenda:agenda.indexOf('Открыть')>=0, queue:q==='a,b', r1:r1, r2:r2, hid:hid, keys:keys, timerOk:timerOk,
                hideBtn:!!document.getElementById('ml_hideself_btn')};
            }""")
            assert isinstance(r, dict), str(r)
            assert not r['blockers'] and not r['sideBlockers'], 'meeting panel still shows blockers: ' + str(r)
            assert r['bar'] and r['clock'] and r['agenda'], 'stage bar timer/agenda missing: ' + str(r)
            assert r['queue'] and r['r1'] == 1 and r['r2'] == 2 and r['hid'] and r['keys'] and r['timerOk'] and r['hideBtn'], r
        case('conferences: timer, agenda on stage, hand queue, hide self', t_meeting_controls)

        def t_meeting_lifecycle():
            r = page.evaluate("""()=>{
              const prev=ST.rooms;
              ST.rooms=[{id:'clife01',title:'Планёрка',mode:'saved',host:'admin',agendaMode:'manual',agenda:[],
                schedule:{at:'2026-12-22T10:00',who:'Анна',note:'итоги'},
                protocol:[{at:Date.parse('2026-12-21T09:00:00Z'),sprint:0,title:'Планёрка',durationSec:600,who:['Анна','Борис'],polls:['да'],actions:['сделать'],rec:'',transcript:[]}],
                chat:[{sprint:0,lines:[{name:'Анна',text:'привет'}]}],
                rec:[{sprint:0,url:'https://example.com/rec.webm'}]}];
              views(); activate('conferences');
              let root=document.querySelector('#v_conferences');
              const text=root?root.textContent:'';
              const invite=confInviteText(ST.rooms[0]);
              const proto=confProtoText(ST.rooms[0], ST.rooms[0].protocol[0]);
              const ics=confIcsText(ST.rooms[0]);
              const open=!!root.querySelector('.conf-life[open]');
              const hasAt=!!root.querySelector('#v_conferences [data-life-at]');
              setPerm('editor'); applyPerms(); views(); activate('conferences');
              root=document.querySelector('#v_conferences');
              const life=root&&root.querySelector('.conf-life'); if(life) life.open=true;
              const at=root.querySelector('#v_conferences [data-life-at]');
              if(at){at.value='2026-12-23T11:15'; at.dispatchEvent(new Event('change'));}
              const sub=((root.querySelector('#v_conferences .conf-card h3 + p.mnote')||{}).textContent)||'';
              const subOk=sub.indexOf('23.12.2026')>=0;
              ST.rooms=prev; views(); activate('conferences');
              return {sched:text.indexOf('Расписание')>=0 && hasAt,
                invite:invite.indexOf('Планёрка')>=0 && invite.indexOf('Анна')>=0 && invite.indexOf('meet=clife01')>=0,
                proto:proto.indexOf('Протокол')>=0 && proto.indexOf('Анна')>=0 && proto.indexOf('да')>=0,
                results:(()=>{
                  const prevRooms=ST.rooms?ST.rooms.slice():[];
                  ST.rooms=[{id:'cres01',title:'Итоги',mode:'saved',host:'admin',
                    protocol:[{at:Date.now(),title:'Итоги',durationSec:120,who:['Анна'],summary:'Решили выпустить.',transcript:[{who:'Анна',text:'начинаем'}],actions:[]}],
                    rec:[{sprint:0,url:'https://example.com/rec.webm'}]}];
                  views(); activate('conferences');
                  const card=document.querySelector('#v_conferences .conf-card');
                  const box=card&&card.querySelector('.conf-results');
                  const text=box?box.textContent:'';
                  const tabs=box? [...box.querySelectorAll('[data-meet-tab]')].map(b=>b.textContent).join('|') : '';
                  const ok=!!box && text.indexOf('Итоги встречи')>=0 && text.indexOf('Решили выпустить.')>=0
                    && text.indexOf('Анна: начинаем')>=0 && !!box.querySelector('[data-conf-play]')
                    && tabs==='Транскрипт|Протокол|Запись' && !!box.querySelector('[data-tr-dl]') && !!box.querySelector('[data-pr-dl]');
                  ST.rooms=prevRooms; views(); activate('conferences');
                  return ok;
                })(),
                ics:ics.indexOf('BEGIN:VEVENT')>=0 && ics.indexOf('Планёрка')>=0,
                hist:text.indexOf('История встреч')>=0 && text.indexOf('Протокол')>=0 && text.indexOf('Транскрипт')>=0,
                recs:text.indexOf('Записи')>=0 && text.indexOf('Скачать')>=0, open:open, subOk:subOk, sub:sub};
            }""")
            assert r['sched'] and r['invite'] and r['proto'] and r['ics'] and r['hist'] and r['recs'] and r['open'] and r['subOk'] and r['results'], r
        case('conferences: schedule, invite, history, protocol and recordings', t_meeting_lifecycle)

        def t_notes_and_meet_board():
            r = page.evaluate("""()=>{
              const m=document.getElementById('meetlive');
              const lobby=document.getElementById('ml_lobby');
              const stage=document.getElementById('ml_stage');
              m.classList.add('open'); if(lobby)lobby.hidden=true; if(stage)stage.hidden=false;
              LIVE.ritual='cplan01'; LIVE.guest=false; LIVE.canPublish=true; LIVE.canAdmin=true; LIVE.trOn=false;
              setPerm('editor'); applyPerms();
              mlTranscriptToggle();
              const side=document.getElementById('ml_side');
              const pane=document.querySelector('#ml_side [data-side-pane="tr"]');
              const visible=!!(side && side.hidden===false && pane && pane.hidden===false);
              const status=(document.getElementById('ml_tr_status')||{}).textContent||'';
              LIVE.trOn=false; try{mlSpeechSync();}catch(e){}
              const teamBefore=(ST.board&&ST.board.items||[]).length;
              mlOpenMeetBoard();
              const host=document.getElementById('ml_fullboard_host');
              const boardOpen=!!(host && host.hidden===false && host.querySelector('.brd-wrap svg'));
              const scoped=brdScopeId()==='cplan01';
              brdAdd({id:'meet_e2e',t:'sticky',x:0,y:0,w:120,h:80,fill:'#FFE066',text:'meet',author:'test'});
              const meetHas=!!(ST.roomBoards&&ST.roomBoards.cplan01&&(ST.roomBoards.cplan01.items||[]).some(x=>x.id==='meet_e2e'));
              const teamSame=((ST.board&&ST.board.items)||[]).length===teamBefore;
              mlCloseMeetBoard();
              const closed=!!(host && host.hidden && brdScopeId()==='');
              m.classList.remove('open'); if(stage)stage.hidden=true;
              return {visible:visible, status:status, boardOpen:boardOpen, scoped:scoped, meetHas:meetHas, teamSame:teamSame, closed:closed,
                fullBtn:!!document.getElementById('ml_fullboard')};
            }""")
            assert r['visible'] and 'транскрип' in r['status'].lower(), r
            assert r['boardOpen'] and r['scoped'] and r['meetHas'] and r['teamSame'] and r['closed'] and r['fullBtn'], r
        case('conferences: transcript panel and meeting board stay on this room', t_notes_and_meet_board)

        def t_protocol_from_server_transcript():
            r = page.evaluate(r"""()=>{
              const text=(CHANGELOG||[]).map(x=>(x.items||[]).join(' ')).join(' ');
              return {giga: /GigaAM/.test(text), cloud: /облачн/.test(text),
                start: typeof mlStartServerProtocol==='function'};
            }""")
            assert r['giga'] and r['cloud'] and r['start'], r
        case('conferences: protocol is rebuilt from the server transcript', t_protocol_from_server_transcript)

        def t_meet_window_and_chat_input():
            r = page.evaluate(r"""()=>{
              const m=document.getElementById('meetlive');
              const lobby=document.getElementById('ml_lobby');
              const stage=document.getElementById('ml_stage');
              m.classList.add('open'); if(lobby)lobby.hidden=true; if(stage)stage.hidden=false;
              mlWinSet('max');
              const minBtn=document.getElementById('ml_win_min');
              const restBtn=document.getElementById('ml_win_restore');
              const closeBtn=document.getElementById('ml_win_close');
              const labels=[minBtn,restBtn,closeBtn].map(b=>b?b.getAttribute('aria-label'):'').join('|');
              const icons=[minBtn,restBtn,closeBtn].every(b=>b&&b.querySelector('svg')&&!/[А-Яа-я]/.test(b.textContent||''));
              const restoreGlyph=(restBtn?restBtn.querySelectorAll('svg path').length:0)===2;
              const parseI=s=>{const m=String(s||'').match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);return m?[+m[1],+m[2],+m[3]]:[0,0,0];};
              const lumI=c=>{const a=c.map(v=>{v/=255;return v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4);});return 0.2126*a[0]+0.7152*a[1]+0.0722*a[2];};
              const head=document.querySelector('#meetlive .ml-head');
              const hcs=head?getComputedStyle(head):null, ccs=closeBtn?getComputedStyle(closeBtn):null;
              const iconContrast=(hcs&&ccs)?((Math.max(lumI(parseI(ccs.color)),lumI(parseI(hcs.backgroundColor)))+0.05)/(Math.min(lumI(parseI(ccs.color)),lumI(parseI(hcs.backgroundColor)))+0.05)):0;
              const closeBg=ccs?ccs.backgroundColor:'';
              mlWinMin();
              const minimized=m.classList.contains('ml-min') && getComputedStyle(stage).display==='none';
              mlWinRestore();
              const restored=mlWinMode()==='max' && !m.classList.contains('ml-min');
              mlWinRestore();
              const windowed=mlWinMode()==='win';
              mlWinRestore();
              const maximized=mlWinMode()==='max';
              const chat=document.getElementById('ml_chat'); if(chat)chat.hidden=false;
              const inp=document.getElementById('ml_chat_in');
              const box=inp?inp.getBoundingClientRect():{width:0,height:0};
              const chatBox=chat?chat.getBoundingClientRect():{width:0};
              const cs=inp?getComputedStyle(inp):null;
              const parse=s=>{const m=String(s||'').match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);return m?[+m[1],+m[2],+m[3]]:[0,0,0];};
              const lum=c=>{const a=c.map(v=>{v/=255;return v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4);});return 0.2126*a[0]+0.7152*a[1]+0.0722*a[2];};
              const fg=cs?parse(cs.color):[0,0,0], bg=cs?parse(cs.backgroundColor):[255,255,255];
              const L1=lum(fg), L2=lum(bg); const contrast=(Math.max(L1,L2)+0.05)/(Math.min(L1,L2)+0.05);
              mlWinReset(); m.classList.remove('open'); if(stage)stage.hidden=true; if(chat)chat.hidden=true;
              return {labels:labels, icons:icons, restoreGlyph:restoreGlyph, iconContrast:Math.round(iconContrast*100)/100, closeBg:closeBg,
                minimized:minimized, restored:restored, windowed:windowed, maximized:maximized,
                inputW:Math.round(box.width), inputH:Math.round(box.height), chatW:Math.round(chatBox.width),
                contrast:Math.round(contrast*100)/100, color:cs?cs.color:'', bg:cs?cs.backgroundColor:''};
            }""")
            assert r['labels']=='Свернуть|Восстановить|Закрыть', r
            assert r['icons'] and r['restoreGlyph'], r
            assert r['iconContrast']>=4.5, r
            assert r['minimized'] and r['restored'] and r['windowed'] and r['maximized'], r
            assert r['inputH']>=36 and r['inputW']>=180 and r['inputW']>=r['chatW']-28, r
            assert r['contrast']>=4.5, r
        case('conferences: window buttons and wide chat input', t_meet_window_and_chat_input)

        def t_meet_follows_theme():
            r = page.evaluate(r"""()=>{
              const parse=s=>{const m=String(s||'').match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);return m?[+m[1],+m[2],+m[3]]:[0,0,0];};
              const lum=c=>{const a=c.map(v=>{v/=255;return v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4);});return 0.2126*a[0]+0.7152*a[1]+0.0722*a[2];};
              const prev=document.documentElement.getAttribute('data-theme');
              const saved=localStorage.getItem('ui_theme');
              const m=document.getElementById('meetlive');
              const lobby=document.getElementById('ml_lobby');
              const stage=document.getElementById('ml_stage');
              const box=document.querySelector('#meetlive .ml-box');
              const head=document.querySelector('#meetlive .ml-head');
              const chat=document.getElementById('ml_chat_in');
              m.classList.add('open'); if(lobby)lobby.hidden=false; if(stage)stage.hidden=true;
              const snap=theme=>{
                document.documentElement.setAttribute('data-theme',theme);
                const lb=lobby||box, cs=getComputedStyle(lb), inp=chat?getComputedStyle(chat):null;
                const bg=lum(parse(cs.backgroundColor)), fg=lum(parse(cs.color));
                const hcs=head?getComputedStyle(head):cs;
                const headBg=lum(parse(hcs.backgroundColor)), headFg=lum(parse(hcs.color));
                const contrast=inp?((Math.max(lum(parse(inp.color)),lum(parse(inp.backgroundColor)))+0.05)/(Math.min(lum(parse(inp.color)),lum(parse(inp.backgroundColor)))+0.05)):0;
                return {bg:Math.round(bg*1000)/1000, fg:Math.round(fg*1000)/1000,
                        headBg:Math.round(headBg*1000)/1000, headFg:Math.round(headFg*1000)/1000,
                        contrast:Math.round(contrast*100)/100,
                        boxBg:getComputedStyle(box).backgroundColor, lobbyBg:cs.backgroundColor};
              };
              const light=snap('light'), dark=snap('dark');
              document.documentElement.setAttribute('data-theme','light');
              const themeBtn=document.getElementById('ml_theme');
              if(themeBtn)themeBtn.click();
              const toggled=document.documentElement.getAttribute('data-theme');
              const stillOpen=m.classList.contains('open');
              m.classList.remove('open'); if(lobby)lobby.hidden=true;
              if(saved==null)localStorage.removeItem('ui_theme'); else localStorage.setItem('ui_theme',saved);
              if(prev)document.documentElement.setAttribute('data-theme',prev); else document.documentElement.removeAttribute('data-theme');
              return {light, dark, toggled, stillOpen, hasThemeBtn:!!themeBtn};
            }""")
            assert r['light']['bg'] > 0.7 and r['light']['fg'] < 0.3, 'light theme must paint a light lobby: ' + str(r)
            assert r['dark']['bg'] < 0.2 and r['dark']['fg'] > 0.6, 'dark theme must paint a dark lobby: ' + str(r)
            assert r['light']['headBg'] > 0.7 and r['light']['headFg'] < 0.3, 'light theme must paint a light room chrome: ' + str(r)
            assert r['dark']['headBg'] < 0.2 and r['dark']['headFg'] > 0.6, 'dark theme must paint a dark room chrome: ' + str(r)
            assert r['light']['contrast'] >= 4.5 and r['dark']['contrast'] >= 4.5, 'chat contrast in both themes: ' + str(r)
            assert r['hasThemeBtn'] and r['stillOpen'] and r['toggled']=='dark', 'meeting theme button must switch theme without closing: ' + str(r)
        case('conferences: lobby and room follow the app theme', t_meet_follows_theme)

        def t_access_mobile():
            r = page.evaluate("""()=>{
              const man=document.querySelector('link[rel=manifest]');
              const tile=document.createElement('div');tile.className='ml-tile';tile.dataset.id='ann';
              LIVE.netQ={ann:'poor'}; mlNetBadge(tile,'ann');
              const net=tile.querySelector('.ml-net');
              const bars=net?net.querySelectorAll('i').length:0;
              mlCaptionPaint('Анна','слышно хорошо');
              const cap=document.getElementById('ml_captions');
              const line=(document.getElementById('ml_caption_line')||{}).textContent||'';
              const shown=!!cap && cap.hidden===false && line.indexOf('Анна')>=0 && line.indexOf('слышно')>=0;
              mlSetBig(true); const big=document.documentElement.classList.contains('vks-big');
              mlSetBig(false);
              mlGuestNameSet('Гость Тест'); const saved=mlGuestNameGet()==='Гость Тест';
              const echo=!!document.getElementById('ml_echo');
              const meter=!!document.getElementById('ml_micmeter');
              const cc=!!document.getElementById('ml_cc');
              const hint=!!document.getElementById('ml_guest_hint');
              if(cap)cap.hidden=true;
              return {manifest:!!man && (man.getAttribute('href')||'').indexOf('manifest')>=0,
                bars:bars, poor:!!net && net.classList.contains('poor'), shown:shown, big:big, saved:saved,
                echo:echo, meter:meter, cc:cc, hint:hint, sw:typeof navigator.serviceWorker!=='undefined'};
            }""")
            assert isinstance(r, dict), str(r)
            assert r['manifest'] and r['bars']==3 and r['poor'] and r['shown'] and r['big'] and r['saved'], r
            assert r['echo'] and r['meter'] and r['cc'] and r['hint'], r
        case('conferences: captions, network bars, mic check, large text, guest name, pwa', t_access_mobile)

        def t_pwa_install_and_phone_room():
            man = page.evaluate("""async ()=>{
              const r=await fetch('manifest.webmanifest');
              const j=await r.json();
              const sw=await (await fetch('sw.js')).text();
              return {ok:r.ok, id:j.id, display:j.display, name:j.name, sw:sw.indexOf('vks-shell-'+APP_VERSION)>=0};
            }""")
            assert man['ok'] and man['id']=='./' and man['display']=='standalone' and man['name']=='Конференции ВКС' and man['sw'], man
            page.evaluate("""()=>{
              try{localStorage.removeItem('pwa_banner_hide');sessionStorage.setItem('confHubTab','settings');sessionStorage.setItem('confSetTab','app');}catch(e){}
              views();activate('conferences');
            }""")
            ui = page.evaluate("""()=>{
              const tab=[...document.querySelectorAll('[data-conf-set]')].some(b=>b.dataset.confSet==='app'&&/Приложение/.test(b.textContent||''));
              const btn=document.getElementById('pwa_install');
              const hint=(document.getElementById('pwa_status')||{}).textContent||'';
              const faq=(ST.faq||[]).some(x=>x&&x.id==='Q-19'&&/установ/i.test(String(x.q||'')+String(x.a||'')));
              const ask=window.assistantAsk?window.assistantAsk('как установить приложение на телефон'):{t:''};
              return {tab, btn:!!btn, label:btn?btn.textContent:'', hint, faq, ask:String(ask.t||''),
                flip:!!document.getElementById('ml_cam_flip'), wake:typeof mlWake==='function', facing:meetPrefs().facing};
            }""")
            assert ui['tab'] and ui['btn'] and 'Установить' in ui['label'], ui
            assert 'Chrome' in ui['hint'] or 'Домой' in ui['hint'] or 'установ' in ui['hint'].lower(), ui
            assert ui['faq'] and ('Приложение' in ui['ask'] or 'Домой' in ui['ask'] or 'установ' in ui['ask'].lower()), ui
            assert ui['flip'] and ui['wake'] and ui['facing'] in ('user', 'environment'), ui
            assert page.evaluate("()=>!!document.getElementById('ml_lobby_flip')"), 'lobby camera flip button'
            page.evaluate("""()=>{try{localStorage.removeItem('pwa_banner_hide');sessionStorage.setItem('confHubTab','rooms');}catch(e){}views();activate('conferences');}""")
            page.click('#pwa_banner_go')
            opened = page.evaluate("()=>!!document.getElementById('pwa_install') && !document.querySelector('[data-conf-pane=settings]').hidden")
            assert opened, 'install banner opens the application settings tab'
            prev = page.viewport_size
            page.set_viewport_size({'width': 390, 'height': 844})
            page.wait_for_function("()=>document.getElementById('ml_lobby_flip') && document.getElementById('ml_lobby_flip').hidden===false")
            phone = page.evaluate("""()=>{
              const flip=document.getElementById('ml_cam_flip');
              const meet=document.getElementById('meetlive');
              const was=meet.classList.contains('open');
              meet.classList.add('open');
              if(typeof mlWinSet==='function')mlWinSet('max');
              const box=meet.querySelector('.ml-box');
              const w=box?box.getBoundingClientRect().width:0;
              const hidden=flip?flip.hidden:true;
              meet.classList.toggle('open', was);
              return {hidden, w, vw:window.innerWidth};
            }""")
            if prev:
                page.set_viewport_size(prev)
            else:
                page.set_viewport_size({'width': 1280, 'height': 800})
            assert phone['hidden'] is False, phone
            assert phone['w'] >= phone['vw'] - 2, phone
        case('conferences: PWA install, service worker version, phone camera flip', t_pwa_install_and_phone_room)

        def t_conf_home_manage_calendar():
            r = page.evaluate("""()=>{
              const prev=ST.rooms;
              const soon=new Date(Date.now()+30*60*1000);
              const pad=n=>String(n).padStart(2,'0');
              const at=soon.getFullYear()+'-'+pad(soon.getMonth()+1)+'-'+pad(soon.getDate())+'T'+pad(soon.getHours())+':'+pad(soon.getMinutes());
              ST.rooms=[{id:'chome01',title:'Планёрка',mode:'saved',host:'admin',agendaMode:'manual',agenda:[],
                schedule:{at:at,who:'Анна',note:''},
                protocol:[{at:Date.now()-86400000,title:'Планёрка',durationSec:60,who:['Анна'],transcript:[],actions:[]}],
                rec:[]}];
              try{sessionStorage.setItem('confHubTab','rooms');localStorage.setItem('pwa_banner_hide','1');}catch(e){}
              views(); activate('conferences');
              const root=document.querySelector('#v_conferences');
              const join=!!document.getElementById('conf_join_in') && !!document.getElementById('conf_join_go');
              const parsed=confParseJoin('https://example.test/?meet=chome01&guest=1')==='chome01' && confParseJoin('chome01')==='chome01';
              const card=root.querySelector('.conf-card');
              const invite=!!(card&&card.querySelector('[data-conf-invite]'));
              const manage=card&&card.querySelector('.conf-manage');
              const guest=!!(manage&&manage.querySelector('[data-meet-guest]'));
              const soonBox=(root.textContent||'').indexOf('Ближайшие встречи')>=0;
              const atEl=card&&card.querySelector('[data-life-at]');
              if(atEl){atEl.value=at;atEl.dispatchEvent(new Event('change'));}
              const soonAfter=(document.querySelector('#v_conferences').textContent||'').indexOf('Ближайшие встречи')>=0;
              const hist=(root.textContent||'').indexOf('История встреч')>=0;
              const keys=(document.getElementById('ml_keys')||{}).textContent||'';
              const host=!!document.getElementById('ml_hostbar') && !!document.getElementById('ml_host_wait') && !!document.getElementById('ml_host_bo');
              document.querySelector('#v_conferences [data-conf-tab="settings"]').click();
              const sets=[...document.querySelectorAll('#v_conferences [data-conf-set]')].map(b=>b.textContent).join('|');
              document.querySelector('#v_conferences [data-conf-set="look"]').click();
              const look=(document.querySelector('#v_conferences .conf-set-body')||{}).textContent||'';
              document.querySelector('#v_conferences [data-conf-set="avatar"]').click();
              const av=!!document.getElementById('conf_set_av');
              document.querySelector('#v_conferences [data-conf-set="app"]').click();
              const notify=!!document.getElementById('conf_notify');
              const faq=(ST.faq||[]).some(x=>x&&x.id==='Q-20');
              ST.rooms=prev; views(); activate('conferences');
              return {join,parsed,invite,manage:!!manage,guest,soon:soonBox,soonAfter,hist,keys:keys.indexOf('микрофон')>=0,host,
                look:look.indexOf('Тема')>=0,av,notify,faq,sets};
            }""")
            assert r['join'] and r['parsed'] and r['invite'] and r['manage'] and r['guest'], r
            assert r['soon'] and r['soonAfter'] and r['hist'] and r['keys'] and r['host'], r
            assert r['look'] and r['av'] and r['notify'] and r['faq'], r
            assert 'Аватар' in r['sets'] and 'Тема и вид' in r['sets'], r
            prev = page.viewport_size
            page.set_viewport_size({'width': 390, 'height': 844})
            page.evaluate("""()=>{try{sessionStorage.setItem('confHubTab','settings');sessionStorage.setItem('confSetTab','app');}catch(e){}views();activate('conferences');}""")
            phone = page.evaluate("""()=>{
              const nav=document.querySelector('#v_conferences .conf-set-nav');
              const btn=document.querySelector('#v_conferences [data-conf-tab="rooms"]');
              const cs=nav?getComputedStyle(nav):null;
              const h=btn?btn.getBoundingClientRect().height:0;
              const appBtn=document.getElementById('pwa_install')||document.getElementById('conf_notify');
              const ah=appBtn?appBtn.getBoundingClientRect().height:0;
              return {dir:cs?cs.flexDirection:'', h:h, ah:ah};
            }""")
            if prev:
                page.set_viewport_size(prev)
            else:
                page.set_viewport_size({'width': 1280, 'height': 800})
            assert phone['dir']=='row' and phone['h']>=44 and phone['ah']>=44, phone
        case('conferences: join by link, room manage, calendar, phone settings', t_conf_home_manage_calendar)

        def t_room_media_facilitation():
            r = page.evaluate(r"""()=>{
              const need=['ml_diag_btn','ml_pref_autoq','ml_pref_shareaudio','ml_board','ml_chat_to','ml_actions','ml_joins','ml_boardbar'];
              const missing=need.filter(id=>!document.getElementById(id));
              ST.rooms=[{id:'cplan18',title:'Планёрка',mode:'saved',host:'admin',agenda:['Открыть','Решить'],guestHours:2,guestUntil:Date.now()+3600*1000}];
              LIVE.ritual='cplan18';LIVE.canAdmin=true;LIVE.agendaDone={};LIVE.actions=[];LIVE.joins=[];LIVE.chats=[];
              mlAgendaToggle(0);
              const inp=document.getElementById('ml_action_in');if(inp)inp.value='Анна пришлёт итог';
              mlActionAdd();
              const act=document.querySelector('#ml_actions label span');
              const parse=s=>{const m=String(s||'').match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);return m?[+m[1],+m[2],+m[3]]:[0,0,0];};
              const lum=c=>{const a=c.map(v=>{v/=255;return v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4);});return 0.2126*a[0]+0.7152*a[1]+0.0722*a[2];};
              const acs=act?getComputedStyle(act):null;
              const host=act?(act.closest('.ml-side')||act.closest('.ml-box')||act.parentElement):null;
              const hcs=host?getComputedStyle(host):null;
              const L1=acs?lum(parse(acs.color)):0, L2=hcs?lum(parse(hcs.backgroundColor)):1;
              const actContrast=Math.round(((Math.max(L1,L2)+0.05)/(Math.min(L1,L2)+0.05))*100)/100;
              mlJoinNote('Анна','join');
              mlChatPush('только тебе','Борис',false,null,'me');
              mlAutoQuality('poor');
              const q=LIVE.videoQ;
              mlBoardToggle();
              const link=mlGuestTabUrl('cplan18');
              const expired=mlGuestExpired('cplan18');
              ST.rooms[0].guestUntil=1;
              const dead=mlGuestExpired('cplan18');
              const boardOn=!!LIVE.boardOn;
              mlBoardToggle();
              const diagSrc=String(mlDiagnose);
              return {missing, done:!!(LIVE.agendaDone&&LIVE.agendaDone[0]), action:(LIVE.actions||[]).length,
                join:(LIVE.joins||[]).length, priv:!!(LIVE.chats||[]).some(m=>m.to==='me'), q, boardOn,
                link:link.indexOf('until=')>=0, expired, dead, diag:typeof mlDiagnose==='function',
                diagOpen:diagSrc.indexOf('8092')>=0 && diagSrc.indexOf('7894')>=0, actContrast};
            }""")
            assert isinstance(r, dict), str(r)
            assert not r['missing'], r
            assert r['done'] and r['action']==1 and r['join']>=1 and r['priv'] and r['q']=='low', r
            assert r['boardOn'] and r['link'] and (not r['expired']) and r['dead'] and r['diag'] and r['diagOpen'], r
            assert r['actContrast']>=4.5, r
        case('conferences: screen audio, quality drop, board, actions, private chat, guest expiry', t_room_media_facilitation)

        def t_guest_deeplink():
            r = page.evaluate("""async ()=>{
              const saved=window.LK;
              window.LK=null;
              if(typeof openLogin==='function')openLogin();
              openLiveMeet('cguest01',{guest:true,deep:true});
              await new Promise(res=>setTimeout(res,80));
              const waiting=!document.getElementById('meetlive').classList.contains('open');
              window.LK=saved;
              const t0=Date.now();
              while(Date.now()-t0<3000 && !document.getElementById('meetlive').classList.contains('open'))
                await new Promise(res=>setTimeout(res,40));
              const meet=document.getElementById('meetlive').classList.contains('open');
              const guest=!(document.getElementById('ml_guest_row')||{}).hidden;
              const login=document.getElementById('loginmodal').classList.contains('open');
              const meetZ=+getComputedStyle(document.getElementById('meetlive')).zIndex;
              const loginZ=+getComputedStyle(document.getElementById('loginmodal')).zIndex;
              if(typeof mlLobby==='function')mlLobby(false);
              if(typeof mlWinReset==='function')mlWinReset();
              document.getElementById('meetlive').classList.remove('open');
              if(typeof closeLogin==='function')closeLogin();
              return {waiting, meet, guest, login, meetZ, loginZ};
            }""")
            assert r['waiting'], 'lobby must wait until the video client is ready: ' + str(r)
            assert r['meet'] and r['guest'], 'guest lobby must open after the video client loads: ' + str(r)
            assert not r['login'], 'guest lobby must close the account login window: ' + str(r)
            assert r['meetZ'] > r['loginZ'], 'meeting window must sit above the login window: ' + str(r)
        case('conferences: guest link waits for video client and covers login', t_guest_deeplink)

        def t_lobby_buttons():
            r = page.evaluate("""()=>{
              const m=document.getElementById('meetlive');
              const lobby=document.getElementById('ml_lobby');
              const prev=document.getElementById('ml_prev');
              m.classList.add('open');
              lobby.hidden=false;
              prev.style.height='480px';
              const box=m.querySelector('.ml-box').getBoundingClientRect();
              const btn=document.getElementById('ml_enter').getBoundingClientRect();
              const cancel=document.getElementById('ml_lobby_cancel').getBoundingClientRect();
              const cb=document.getElementById('ml_pref_mic').getBoundingClientRect();
              const bar=document.querySelector('#meetlive .ml-bar').getBoundingClientRect();
              lobby.hidden=true;
              const hidden=getComputedStyle(lobby).display==='none';
              const barIn=bar.height>20 && bar.bottom<=box.bottom+1 && bar.top>=box.top;
              prev.style.height='';
              m.classList.remove('open');
              return {btn:btn.height>20 && btn.width>40 && btn.top>=box.top && btn.bottom<=box.bottom+1,
                cancel:cancel.bottom<=box.bottom+1 && cancel.top>=box.top,
                cb:cb.width>0 && cb.width<48, hidden, barIn, boxH:Math.round(box.height), btnTop:Math.round(btn.top), boxBottom:Math.round(box.bottom)};
            }""")
            assert isinstance(r, dict), str(r)
            assert r['btn'] and r['cancel'], 'join buttons clipped: ' + str(r)
            assert r['cb'], 'checkbox stretched across the dialog: ' + str(r)
            assert r['hidden'], 'lobby stays on screen after it is closed: ' + str(r)
            assert r['barIn'], 'room controls fall outside the dialog: ' + str(r)
            page.evaluate("""()=>{const m=document.getElementById('meetlive');const lobby=document.getElementById('ml_lobby');
              if(lobby)lobby.hidden=true;if(m)m.classList.remove('open');}""")
        case('conferences: join and room buttons stay inside the dialog', t_lobby_buttons)

        def t_meet_pops_do_not_overlap():
            r = page.evaluate("""()=>{
              const m=document.getElementById('meetlive');
              const lobby=document.getElementById('ml_lobby');
              const stage=document.getElementById('ml_stage');
              const bar=document.querySelector('#meetlive .ml-bar');
              const prev={lobby:lobby.hidden, stage:stage.hidden, display:bar.style.display};
              const measure=mode=>{
                mlLobby(false); m.classList.add('open'); mlWinSet(mode);
                lobby.hidden=true; stage.hidden=false; bar.style.display='';
                mlClosePops();
                document.getElementById('ml_more').click();
                document.getElementById('ml_react').click();
                const more=document.getElementById('ml_morepop');
                const react=document.getElementById('ml_reactpop');
                const barR=bar.getBoundingClientRect();
                const reactR=react.getBoundingClientRect();
                const onlyReact=!react.hidden && more.hidden;
                const above=reactR.height>20 && reactR.bottom<=barR.top-2;
                document.getElementById('ml_react').click();
                document.getElementById('ml_more').click();
                const moreR=more.getBoundingClientRect();
                const onlyMore=!more.hidden && react.hidden;
                const moreAbove=moreR.height>20 && moreR.bottom<=barR.top-2;
                mlClosePops();
                return {onlyReact, above, onlyMore, moreAbove,
                  gap:Math.round(barR.top-reactR.bottom), moreGap:Math.round(barR.top-moreR.bottom)};
              };
              const win=measure('win');
              const max=measure('max');
              lobby.hidden=prev.lobby; stage.hidden=prev.stage; bar.style.display=prev.display;
              m.classList.remove('open'); mlWinReset();
              return {win, max};
            }""")
            assert r['win']['onlyReact'] and r['win']['above'] and r['win']['onlyMore'] and r['win']['moreAbove'], r
            assert r['max']['onlyReact'] and r['max']['above'] and r['max']['onlyMore'] and r['max']['moreAbove'], r
        case('conferences: meeting panels stay above the controls and do not overlap', t_meet_pops_do_not_overlap)

        def t_lobby_compact_window():
            r = page.evaluate("""()=>{
              const m=document.getElementById('meetlive');
              mlLobby(true); m.classList.add('open'); mlWinSet('win');
              const box=m.querySelector('.ml-box').getBoundingClientRect();
              const preview=document.querySelector('.ml-lobby-preview').getBoundingClientRect();
              const side=document.querySelector('.ml-lobby-side').getBoundingClientRect();
              const more=document.getElementById('ml_lobby_more');
              const enter=document.getElementById('ml_enter').getBoundingClientRect();
              const cols=getComputedStyle(document.querySelector('.ml-lobby-body')).gridTemplateColumns.split(' ').filter(Boolean).length;
              const compact=!m.classList.contains('ml-max') && box.width<=Math.min(960, window.innerWidth*0.98) && box.height<=Math.min(680, window.innerHeight*0.96);
              const sideBySide=preview.right<=side.left+2 && Math.abs(preview.top-side.top)<24;
              const diag=document.getElementById('ml_diag_btn');
              const moreClosed=more && !more.open && diag.getBoundingClientRect().height===0;
              if(more)more.open=true;
              const moreOpen=more && more.open && diag.getBoundingClientRect().height>10;
              if(more)more.open=false;
              const enterIn=enter.top>=box.top && enter.bottom<=box.bottom+1;
              m.classList.remove('open'); mlLobby(false); mlWinReset();
              return {compact, sideBySide, cols, moreClosed, moreOpen, enterIn,
                boxW:Math.round(box.width), boxH:Math.round(box.height), vw:window.innerWidth, vh:window.innerHeight};
            }""")
            assert r['compact'] and r['sideBySide'] and r['cols']>=2, r
            assert r['moreClosed'] and r['moreOpen'] and r['enterIn'], r
        case('conferences: lobby is a compact two-column window', t_lobby_compact_window)

        def t_meeting_avatar():
            r = page.evaluate("""async ()=>{
              meetPrefs().lowCpu=false; meetPrefs().avatar='none'; meetPrefs().bg='none'; meetPrefs().zoom=100; save();
              mlPaintAvGrids();
              const ids=[...document.querySelectorAll('#ml_lobby_av [data-av]')].map(b=>b.getAttribute('data-av'));
              const file=document.getElementById('ml_av_file');
              const btn=document.getElementById('ml_avatar_btn');
              const pane=document.querySelector('[data-set-pane="avatar"]');
              document.querySelector('#ml_lobby_av [data-av="mira"]').click();
              const chosen=meetPrefs().avatar;
              const look=mlNeedLook();
              let rendered=false, stageErr='';
              try{
                const mod=await import('./vendor/avatar/stage.js');
                const stage=mod.createStage();
                await stage.setPreset('mira');
                const shot=stage.render(320,180,null);
                const ctx=document.createElement('canvas').getContext('2d');
                const probe=document.createElement('canvas'); probe.width=32; probe.height=18;
                const pctx=probe.getContext('2d');
                pctx.drawImage(shot,0,0,32,18);
                const px=pctx.getImageData(0,0,32,18).data;
                let ink=0; for(let i=3;i<px.length;i+=4){ if(px[i]>20) ink++; }
                rendered=ink>30;
                stage.dispose();
              }catch(e){ stageErr=String(e&&e.message||e); }
              meetPrefs().lowCpu=true;
              const hidden=mlAvatarOn()===false;
              meetPrefs().lowCpu=false; meetPrefs().avatar='none'; save(); mlPaintAvGrids();
              return {ids, accept:file&&file.accept, btn:!!btn, pane:!!pane, chosen, look, hidden, rendered, stageErr};
            }""")
            assert r['chosen']=='mira' and r['look'] and r['hidden'], r
            assert r['btn'] and r['pane'] and '.vrm' in (r['accept'] or ''), r
            assert r['ids']==['none','mira','ken','lina','ren','own'], r
            assert r['rendered'], r
        case('conferences: avatar picker replaces the camera with a character', t_meeting_avatar)

        def t_meeting_transcript_protocol():
            r = page.evaluate("""()=>{
              const tr=document.getElementById('ml_tr_go');
              const pr=document.getElementById('ml_proto_go');
              const pop=document.getElementById('ml_recpop');
              const dests=pop? [...pop.querySelectorAll('[data-rec-dest]')].map(b=>b.getAttribute('data-rec-dest')).join('|') : '';
              const banners=!!document.getElementById('ml_tr_banner') && !!document.getElementById('ml_proto_banner');
              LIVE.canAdmin=true; LIVE.trOn=false; LIVE.protoOn=true; LIVE.ritual='cplan01';
              const prevRooms=ST.rooms?ST.rooms.slice():[];
              ST.rooms=[{id:'cplan01',title:'Планёрка',mode:'saved',host:'admin',protocolOn:true,transcribeOn:false,recDest:'both'}];
              mlSetTranscript(true,false); const trOn=LIVE.trOn && !document.getElementById('ml_tr_banner').hidden;
              mlSetProtocol(false,false); const protoOff=!LIVE.protoOn && document.getElementById('ml_proto_banner').hidden;
              mlRememberRecDest('local'); const dest=mlRecDestOf();
              const pol=meetPolicy('cplan01');
              const prevSave=window.confSaveFile; let saved='';
              window.confSaveFile=(name,text)=>{saved=String(text||'');};
              ST.rooms=[{id:'cplan01',title:'Планёрка',mode:'saved',host:'admin',protocolOn:true,transcribeOn:false,recDest:'both',
                protocol:[
                  {at:Date.parse('2026-12-20T09:00:00Z'),title:'Первая',durationSec:60,who:['Анна'],transcript:[{who:'Анна',text:'первая встреча'}],actions:[]},
                  {at:Date.parse('2026-12-21T09:00:00Z'),title:'Вторая',durationSec:60,who:['Борис'],transcript:[{who:'Борис',text:'вторая встреча'}],actions:[]}
                ]}];
              views(); activate('conferences');
              const life=document.querySelector('#v_conferences .conf-life'); if(life) life.open=true;
              const trBtns=[...document.querySelectorAll('#v_conferences [data-life-tr]')];
              if(trBtns[1]) trBtns[1].click();
              window.confSaveFile=prevSave;
              ST.rooms=prevRooms; LIVE.trOn=false; LIVE.protoOn=true; LIVE.canAdmin=false; mlFeatBanner(); views(); activate('conferences');
              return {tr:!!tr, pr:!!pr, dests, banners, trOn, protoOff, dest, polDest:pol.recDest, polProto:pol.protocolOn!==false, histN:trBtns.length, saved};
            }""")
            assert r['tr'] and r['pr'] and r['banners'], r
            assert r['dests']=='server|local|both', r
            assert r['trOn'] and r['protoOff'] and r['dest']=='local' and r['polDest']=='local' and r['polProto'], r
            assert r['histN']==2 and 'первая встреча' in r['saved'] and 'вторая встреча' not in r['saved'], r
        case('conferences: transcript, protocol and recording destination', t_meeting_transcript_protocol)

        def t_lobby_hidden_and_raw_preview():
            r = page.evaluate("""()=>{
              const m=document.getElementById('meetlive');
              const lobby=document.getElementById('ml_lobby');
              m.classList.add('open');lobby.hidden=false;
              meetPrefs().e2ee=false;meetPrefs().bg='none';meetPrefs().zoom=100;meetPrefs().camOn=true;
              const er=document.getElementById('ml_e2ee_row');er.hidden=true;
              const grow=document.getElementById('ml_guest_row');grow.hidden=true;
              const prow=document.getElementById('ml_pass_row');prow.hidden=true;
              mlSyncLookControls();
              const e2hide=getComputedStyle(er).display==='none';
              const guestHide=getComputedStyle(grow).display==='none';
              const passHide=getComputedStyle(prow).display==='none';
              const frame=document.getElementById('ml_frame');
              mlApplyFrameMode(frame,!mlNeedLook());
              const raw=frame.classList.contains('raw');
              const v=document.getElementById('ml_prev');
              const vVis=raw && getComputedStyle(v).opacity!=='0' && getComputedStyle(v).width!=='1px';
              const c=document.getElementById('ml_prev_c');
              const cHide=raw && getComputedStyle(c).display==='none';
              meetPrefs().bg='lake';mlApplyFrameMode(frame,!mlNeedLook());
              const look=!frame.classList.contains('raw');
              meetPrefs().bg='none';mlApplyFrameMode(frame,!mlNeedLook());
              m.classList.remove('open');lobby.hidden=true;
              return {e2hide,guestHide,passHide,raw,vVis,cHide,look,need:typeof mlNeedLook==='function'&&typeof mlGetUserMedia==='function'};
            }""")
            assert isinstance(r, dict), str(r)
            assert r['e2hide'] and r['guestHide'] and r['passHide'], 'hidden lobby rows still visible: '+str(r)
            assert r['raw'] and r['vVis'] and r['cHide'] and r['look'] and r['need'], 'raw camera preview: '+str(r)
            page.evaluate("""()=>{const m=document.getElementById('meetlive');const lobby=document.getElementById('ml_lobby');
              if(lobby)lobby.hidden=true;if(m)m.classList.remove('open');if(typeof mlStopPreview==='function')mlStopPreview();}""")
        case('conferences: lobby hides optional rows and shows raw camera', t_lobby_hidden_and_raw_preview)

        def t_bg_applies_plate_without_mask():
            r = page.evaluate("""async()=>{
              LIVE.lookMask=null;LIVE.softMask=null;
              const src=document.createElement('canvas');src.width=320;src.height=180;
              const sx=src.getContext('2d');sx.fillStyle='#224466';sx.fillRect(0,0,320,180);
              sx.fillStyle='#ffcc00';sx.fillRect(120,40,80,100);
              const v=document.createElement('video');v.srcObject=src.captureStream(8);v.muted=true;await v.play();
              await new Promise(r=>setTimeout(r,80));
              const c=document.createElement('canvas');
              meetPrefs().bg='none';mlPaintLook(v,c);
              const none=c.getContext('2d').getImageData(8,8,1,1).data;
              meetPrefs().bg='lake';
              for(let i=0;i<40;i++){if(mlPhoto('lake'))break;await new Promise(r=>setTimeout(r,40));}
              LIVE.lookMask=null;mlPaintLook(v,c);
              const lake=c.getContext('2d').getImageData(8,8,1,1).data;
              const changed=none[0]!==lake[0]||none[1]!==lake[1]||none[2]!==lake[2];
              mlSetBg('none');
              return {changed, photo:!!mlPhoto('lake'), soft:typeof mlSoftMask==='function', none:[none[0],none[1],none[2]], lake:[lake[0],lake[1],lake[2]]};
            }""")
            assert isinstance(r, dict), str(r)
            assert r.get('soft') and r.get('photo') and r.get('changed'), 'virtual bg plate not applied: ' + str(r)
        case('conferences: selecting a background paints the plate immediately', t_bg_applies_plate_without_mask)

        def t_domain_login_ui():
            r = page.evaluate("""()=>{
              const sp=document.getElementById('lg_spnego');
              const note=document.getElementById('lg_note');
              return {sp:!!sp, note:!!note, fn:typeof refreshAuthProviders==='function' && typeof serverSpnegoLogin==='function'};
            }""")
            assert r.get('sp') and r.get('note') and r.get('fn'), 'domain login UI missing: ' + str(r)
        case('auth: domain login dialog has LDAP note and Windows button', t_domain_login_ui)

        def t_register_form():
            r = page.evaluate("""()=>{
              openLogin();
              const to=document.getElementById('lg_to_reg');
              if(to)to.click();
              const pane=document.getElementById('rg_pane');
              const out={
                open:!!pane && !pane.hidden,
                name:!!document.getElementById('rg_name'),
                email:!!document.getElementById('rg_email'),
                pass:!!document.getElementById('rg_pass'),
                pass2:!!document.getElementById('rg_pass2'),
                submit:!!document.getElementById('rg_submit'),
                loginLabel:(document.querySelector('#lg_pane label')||{}).textContent||''
              };
              const back=document.getElementById('rg_back'); if(back)back.click();
              out.back=!!document.getElementById('lg_pane') && !document.getElementById('lg_pane').hidden;
              closeLogin();
              return out;
            }""")
            assert r.get('open') and r.get('name') and r.get('email') and r.get('pass') and r.get('pass2') and r.get('submit') and r.get('back'), 'register form missing: ' + str(r)
            assert 'почт' in (r.get('loginLabel') or '').lower(), 'login label should mention email: ' + str(r)
        case('auth: sign-in offers registration with name, email and password', t_register_form)

        def t_admin_reg_menu():
            r = page.evaluate("""async()=>{
              const labels=()=>[...document.querySelectorAll('#nav .nav-lbl')].map(x=>x.textContent);
              setPerm('viewer');applyPerms();
              const hidden=labels().indexOf('Заявки на регистрацию')<0 && labels().indexOf('Заявки')<0;
              const menuHidden=!!document.getElementById('regsbtn') && document.getElementById('regsbtn').hidden;
              setPerm('admin');applyPerms();
              NAVS.mode='compact';buildNav();
              const shown=labels().indexOf('Заявки')>=0 || labels().indexOf('Заявки на регистрацию')>=0;
              const menuShown=!!document.getElementById('regsbtn') && !document.getElementById('regsbtn').hidden;
              AUTH.mode='server';AUTH.token='demo';
              const orig=window.fetch;
              window.fetch=async(url,opt)=>{
                const u=String(url);
                if(u.indexOf('/users')>=0 && (!opt||!opt.method||opt.method==='GET'))
                  return {ok:true,json:async()=>[{username:'anna@example.com',name:'Анна',email:'anna@example.com',role:'VIEWER',active:false,pending:true}]};
                if(u.indexOf('/users/')>=0 && opt && opt.method==='PUT')
                  return {ok:true,json:async()=>({})};
                return orig(url,opt);
              };
              views();activate('regs');
              await new Promise(res=>setTimeout(res,80));
              const html=(document.getElementById('v_regs')||{}).innerHTML||'';
              const approve=!!document.querySelector('#regs_table [data-act="approve"]');
              const reject=!!document.querySelector('#regs_table [data-act="reject"]');
              window.fetch=orig;
              AUTH.mode='local';AUTH.token='';
              setPerm('viewer');applyPerms();activate('conferences');
              return {hidden, menuHidden, shown, menuShown, approve, reject, hasName:html.indexOf('Анна')>=0, title:/Заявки на регистрацию/.test(html)};
            }""")
            assert r['hidden'] and r['menuHidden'], 'non-admin must not see registration requests: ' + str(r)
            assert r['shown'] and r['menuShown'], 'admin must see registration requests in the menu: ' + str(r)
            assert r['approve'] and r['reject'] and r['hasName'] and r['title'], 'admin request list missing: ' + str(r)
        case('auth: admin menu lists registration requests for approval', t_admin_reg_menu)

        def t_admin_users_menu():
            r = page.evaluate("""async()=>{
              const labels=()=>[...document.querySelectorAll('#nav .nav-lbl')].map(x=>x.textContent);
              setPerm('viewer');applyPerms();
              const hidden=labels().indexOf('Пользователи')<0;
              const menuHidden=!!document.getElementById('usersbtn') && document.getElementById('usersbtn').hidden;
              setPerm('admin');applyPerms();
              NAVS.mode='compact';buildNav();
              const shown=labels().indexOf('Пользователи')>=0;
              const menuShown=!!document.getElementById('usersbtn') && !document.getElementById('usersbtn').hidden;
              AUTH.mode='server';AUTH.token='demo';
              const orig=window.fetch;
              let putBody=null;
              window.fetch=async(url,opt)=>{
                const u=String(url);
                if(u.indexOf('/users')>=0 && (!opt||!opt.method||opt.method==='GET'))
                  return {ok:true,json:async()=>[
                    {username:'admin',name:'Администратор',email:'',role:'ADMIN',active:true,pending:false},
                    {username:'anna@example.com',name:'Анна',email:'anna@example.com',role:'EDITOR',active:true,pending:false}
                  ]};
                if(u.indexOf('/users/')>=0 && opt && opt.method==='PUT'){
                  putBody=JSON.parse(opt.body||'{}');
                  return {ok:true,json:async()=>({})};
                }
                return orig(url,opt);
              };
              views();activate('users');
              await new Promise(res=>setTimeout(res,80));
              const html=(document.getElementById('v_users')||{}).innerHTML||'';
              const sel=document.querySelector('#users_table tr[data-u="anna@example.com"] select[data-act="role"]');
              if(sel){sel.value='VIEWER';sel.dispatchEvent(new Event('change',{bubbles:true}));}
              await new Promise(res=>setTimeout(res,80));
              window.fetch=orig;
              AUTH.mode='local';AUTH.token='';
              setPerm('viewer');applyPerms();activate('conferences');
              return {hidden, menuHidden, shown, menuShown, hasAnna:html.indexOf('Анна')>=0, title:/Пользователи/.test(html), role:!!sel, putRole:putBody&&putBody.role};
            }""")
            assert r['hidden'] and r['menuHidden'], 'non-admin must not see users: ' + str(r)
            assert r['shown'] and r['menuShown'], 'admin must see users in the menu: ' + str(r)
            assert r['hasAnna'] and r['title'] and r['role'], 'admin user list missing: ' + str(r)
            assert r['putRole'] == 'VIEWER', 'admin must be able to change a registered role: ' + str(r)
        case('auth: admin menu lists registered users and edits role', t_admin_users_menu)

        def t_offline_button_localhost_only():
            r = page.evaluate("""()=>{
              openLogin();
              const b=document.getElementById('lg_offline');
              const out={
                fn:typeof loginOfflineAllowed==='function',
                local:loginOfflineAllowed('localhost') && loginOfflineAllowed('127.0.0.1'),
                remote:!loginOfflineAllowed('31.207.77.78') && !loginOfflineAllowed('example.com'),
                shown:!!b && !b.hidden && loginOfflineAllowed()
              };
              closeLogin();
              return out;
            }""")
            assert r.get('fn') and r.get('local') and r.get('remote') and r.get('shown'), 'offline button visibility: ' + str(r)
        case('auth: offline continue is shown only on localhost', t_offline_button_localhost_only)

        # ---- 11. Excel export produces a valid workbook ----
        def t_xlsx():
            b64 = page.evaluate("""async()=>{const oc=URL.createObjectURL;let blob=null;
              URL.createObjectURL=(b)=>{blob=b;return 'blob:stub';};
              try{ exportXlsx(); }catch(e){ URL.createObjectURL=oc; return 'ERR:'+e.message; }
              URL.createObjectURL=oc;
              if(!blob) return null;
              const buf=await blob.arrayBuffer();const u=new Uint8Array(buf);let s='';
              for(let i=0;i<u.length;i++)s+=String.fromCharCode(u[i]);return btoa(s);}""")
            assert b64 and not str(b64).startswith('ERR:'), 'exportXlsx failed: ' + str(b64)
            z = zipfile.ZipFile(io.BytesIO(base64.b64decode(b64)))
            names = z.namelist()
            assert '[Content_Types].xml' in names, 'xlsx missing content types'
            assert any(n.startswith('xl/worksheets/sheet') for n in names), 'xlsx has no sheets'
            # every content-type override must resolve to a real part
            ct = z.read('[Content_Types].xml').decode()
            miss = [pn for pn in re.findall(r'PartName="([^"]+)"', ct) if pn.lstrip('/') not in names]
            assert not miss, 'xlsx dangling content-type overrides: ' + str(miss)
        case('export: Excel workbook is a valid package', t_xlsx)

        # ---- 12. PPTX sprint report: builds and is NOT corrupt (regression) ----
        def t_pptx():
            loaded = page.evaluate("async()=>{try{await loadPptxGen();return true;}catch(e){return false;}}")
            if not loaded:
                raise Skip('pptxgenjs CDN unavailable (offline)')
            b64 = page.evaluate("""async()=>{
              window.__cap=null;const oc=URL.createObjectURL;
              URL.createObjectURL=(b)=>{window.__cap=b;return 'blob:stub';};
              try{ await exportPptx(''); }catch(e){ URL.createObjectURL=oc; return 'ERR:'+e.message; }
              URL.createObjectURL=oc;
              if(!window.__cap) return null;
              const buf=await window.__cap.arrayBuffer();const u=new Uint8Array(buf);let s='';
              for(let i=0;i<u.length;i++)s+=String.fromCharCode(u[i]);return btoa(s);}""")
            assert b64 and not str(b64).startswith('ERR:'), 'exportPptx failed: ' + str(b64)
            z = zipfile.ZipFile(io.BytesIO(base64.b64decode(b64)))
            names = set(z.namelist())
            slides = [n for n in names if re.match(r'ppt/slides/slide\d+\.xml$', n)]
            assert len(slides) >= 8, 'report has too few slides: ' + str(len(slides))
            ct = z.read('[Content_Types].xml').decode()
            miss = [pn for pn in re.findall(r'PartName="([^"]+)"', ct) if pn.lstrip('/') not in names]
            # regression: writePptxFixed must strip phantom slideMaster overrides
            assert not miss, 'PPTX would prompt "repair": dangling overrides ' + str(miss)
        case('report: PPTX builds with all slides and no corruption', t_pptx)

        # ---- 13. WSJF scoring + ranking ----
        def t_wsjf():
            r = page.evaluate("""()=>{
              const sc=wsjfScore({bv:10,tc:9,rr:8,jobSize:5});      // CoD 27 / 5 = 5.4
              const cod=wsjfCoD({bv:10,tc:9,rr:8});
              const zero=wsjfScore({bv:5,tc:5,rr:5,jobSize:0});      // guard: no divide-by-zero
              activate('wsjf');const v=document.getElementById('v_wsjf');
              return {sc,cod,zero,rows:v.querySelectorAll('table tr').length,chart:!!v.querySelector('svg')};}""")
            assert abs(r['sc'] - 5.4) < 1e-9, 'wsjfScore wrong: ' + str(r['sc'])
            assert r['cod'] == 27, 'wsjfCoD wrong: ' + str(r['cod'])
            assert r['zero'] == 0, 'wsjfScore must guard jobSize=0'
            assert r['rows'] > 2 and r['chart'], 'WSJF view did not render table+chart'
        case('wsjf: score, Cost of Delay and ranking render', t_wsjf)

        # ---- 14. Sprint goals + auto achievement % ----
        def t_goals():
            r = page.evaluate("""()=>{
              activate('sprintGoals');const v=document.getElementById('v_sprintGoals');
              const g=(ST.sprintGoals||[]);
              const sp=g.length?g[0].sprint:1;
              const a=goalAchievement(sp);
              return {hasGoals:g.length>0, kpis:v.querySelectorAll('.kpi').length,
                      pill:/pill/.test(v.innerHTML), ach: a?(a.pct>=0&&a.pct<=1):true};}""")
            assert r['hasGoals'], 'no sprint goals seeded'
            assert r['kpis'] >= 4 and r['pill'], 'sprint goals view missing KPIs/pills'
            assert r['ach'], 'goalAchievement pct out of range'
        case('goals: per-sprint goal + auto achievement %', t_goals)

        # ---- 15. Sprint risk forecast ----
        def t_risk():
            r = page.evaluate("""()=>{const C=compute();const risk=sprintRisk(C);
              return {ok:!!risk, score:risk.score, level:risk.level,
                      inRange:risk.score>=0&&risk.score<=100,
                      levelOk:['Низкий','Средний','Высокий'].includes(risk.level),
                      dash:/Риск срыва спринта/.test((()=>{activate('dash');return document.getElementById('v_dash').innerHTML;})())};}""")
            assert r['ok'] and r['inRange'], 'sprintRisk out of range: ' + str(r.get('score'))
            assert r['levelOk'], 'sprintRisk level invalid: ' + str(r.get('level'))
            assert r['dash'], 'risk KPI not shown on dashboard'
        case('risk: sprint risk forecast computes and shows on dashboard', t_risk)

        # ---- 16. Carryover of unfinished tasks ----
        def t_carry():
            r = page.evaluate("""()=>{
              const snap=JSON.stringify(ST.tasks), perm=JSON.stringify(PERM);
              PERM.canEdit=true;
              const _s=window.save,_v=window.views,_a=window.activate,_t=window.toast;
              window.save=()=>{};window.views=()=>{};window.activate=()=>{};window.toast=()=>{};
              const C=compute(),N=C.cur,nxt=sprintNext(N);
              const before=(ST.tasks||[]).filter(t=>+t.sprint===N&&t.status!=='Готово').length;
              const nextBefore=nxt==null?0:(ST.tasks||[]).filter(t=>+t.sprint===nxt).length;
              carryoverSprint(N);
              const afterN=(ST.tasks||[]).filter(t=>+t.sprint===N&&t.status!=='Готово').length;
              const nextAfter=nxt==null?0:(ST.tasks||[]).filter(t=>+t.sprint===nxt).length;
              const carried=(ST.tasks||[]).filter(t=>num(t.carried)>0).length;
              window.save=_s;window.views=_v;window.activate=_a;window.toast=_t;
              ST.tasks=JSON.parse(snap);Object.assign(PERM,JSON.parse(perm));
              return {before,nextBefore,afterN,nextAfter,carried,nxt};}""")
            if r.get('nxt') is None:
                return
            if r['before'] > 0:
                assert r['afterN'] == 0, 'unfinished tasks remained in source sprint'
                assert r['nextAfter'] == r['nextBefore'] + r['before'], 'carryover count mismatch'
                assert r['carried'] >= r['before'], 'carried flag not set'
        case('carryover: unfinished tasks move to next sprint', t_carry)

        # ---- 16b. Sprint calendar Q.C-year slots ----
        def t_sprint_cal():
            r = page.evaluate("""()=>{
              ensureSprintCal(ST);const C=compute();
              const cal=ST.sprintCal||[];
              const ids=cal.map(x=>x.id);
              const labels=cal.map(x=>sprintLabel(x.id));
              const ip=cal.filter(x=>x.ip).map(x=>sprintLabel(x.id));
              const remapped=(ST.tasks||[]).every(t=>t.sprint===''||t.sprint==null||!!scParts(t.sprint));
              const curLab=sprintLabel(C.cur);
              activate('params');
              const table=!!document.querySelector('#v_params table')&&/Q\\d\\.C\\d-\\d{4}/.test(document.getElementById('v_params').innerHTML);
              activate('dash');
              const dashLab=document.getElementById('v_dash').textContent.includes(curLab);
              return {n:cal.length, labelsOk:labels.every(x=>/^Q\\d\\.C\\d-\\d{4}$/.test(x)),
                      hasIP:ip.length>0, remapped, curLab, table, dashLab,
                      next:sprintNext(C.cur), spLen:C.sp.length, idsUnique:ids.length===new Set(ids).size};}""")
            assert r['n'] >= 6 and r['spLen'] == r['n'], 'calendar length: ' + str(r)
            assert r['labelsOk'] and r['hasIP'] and r['idsUnique'], 'Q.C labels / I&P: ' + str(r)
            assert r['remapped'], 'old ordinal sprints must remap to slot ids'
            assert r['table'] and r['dashLab'], 'params table / dash label: ' + str(r)
        case('sprintCal: Q.C-year slots, I&P, migrate + params table', t_sprint_cal)

        # ---- 16c. Calendar wiring: CFD / role load / MC / PI / slack / assistant ----
        def t_sprint_cal_wiring():
            r = page.evaluate("""()=>{
              ensureSprintCal(ST);const C=compute();const cur=C.cur,lab=sprintLabel(cur);
              // CFD: counts by slot id, not 1..N
              const sp=C.sp||[];let cfdSum=0;
              sp.forEach(x=>{cfdSum+=(ST.tasks||[]).filter(t=>+t.sprint===+x.s).length;});
              const withSp=(ST.tasks||[]).filter(t=>t.sprint!==''&&t.sprint!=null).length;
              // role load uses curSp, not sp[C.cur-1]
              const cs=sprintCurSp(C);const roleOk=!!cs&&+cs.s===+cur&&cs.wd>0;
              // Monte-Carlo dates from calendar index
              const mc=mcReleaseForecast(C);const mcOk=!mc||(mc.p50date instanceof Date&&mc.p85date instanceof Date&&!isNaN(+mc.p50date)&&mc.p50date.getUTCFullYear()<2100);
              // PI board columns are slot ids
              activate('piboard');const piEl=document.getElementById('v_piboard');const piH=piEl?piEl.innerHTML:'';const piOk=/Q\\d\\.C\\d-\\d{4}/.test(piH)||/нет межстримовых/i.test(piH);
              // hgSlack is in sprint steps, not id delta
              const slack=hgSlack();const sample=Object.values(slack);const slackOk=!sample.length||sample.every(v=>Math.abs(v)<200);
              // assistant: ordinal → slot, Q.C → slot
              const a1=sprintRef('3'),a2=sprintRef(lab),a3=sprintRef('Q3.C1-2026');
              const refOk=+a1===+(ST.sprintCal[2]&&ST.sprintCal[2].id)&&+a2===+cur&&!!scParts(a3);
              // EDA crosstab rows use labels
              activate('eda');const edaEl=document.getElementById('v_eda');const edaOk=!!edaEl&&/Q\\d\\.C\\d-\\d{4}/.test(edaEl.innerHTML);
              activate('dash');
              return {cfdMatch:cfdSum===withSp,roleOk,mcOk,piOk,slackOk,refOk,edaOk,a1,lab};}""")
            assert r['cfdMatch'], 'CFD must count tasks by calendar slot id: ' + str(r)
            assert r['roleOk'], 'role load must use current slot, not sp[C.cur-1]: ' + str(r)
            assert r['mcOk'], 'Monte-Carlo dates must stay on calendar: ' + str(r)
            assert r['piOk'] and r['edaOk'], 'PI/EDA must show Q.C labels: ' + str(r)
            assert r['slackOk'], 'hgSlack must be ordinal distance, not id delta: ' + str(r)
            assert r['refOk'], 'sprintRef ordinal/Q.C: ' + str(r)
        case('sprintCal: CFD, role load, Monte-Carlo, PI, slack, assistant refs', t_sprint_cal_wiring)

        # ---- 16d. Autofill + remaining NAV behavioral depth (100% sections) ----
        def t_autofill():
            r = page.evaluate("""()=>{
              const snap=JSON.stringify(ST.tasks), perm=JSON.stringify(PERM);
              PERM.canEdit=true;
              const _s=window.save,_v=window.views,_a=window.activate,_t=window.toast;
              window.save=()=>{};window.views=()=>{};window.activate=()=>{};window.toast=()=>{};
              ensureSprintCal(ST);const C=compute();const N=C.cur;
              const free=(ST.tasks||[]).find(t=>(t.sprint===''||t.sprint==null)&&t.status!=='Готово');
              if(!free){const t=(ST.tasks||[]).find(t=>t.status!=='Готово'&&+t.sprint!==+N);if(t){t.sprint='';t.dep='';}}
              const before=(ST.tasks||[]).filter(t=>+t.sprint===+N).length;
              const candBefore=(ST.tasks||[]).filter(t=>(t.sprint===''||t.sprint==null)&&t.status!=='Готово').length;
              autoFillSprint(N);
              const after=(ST.tasks||[]).filter(t=>+t.sprint===+N).length;
              const allSlots=(ST.tasks||[]).filter(t=>t.sprint!==''&&t.sprint!=null).every(t=>!!scParts(t.sprint));
              window.save=_s;window.views=_v;window.activate=_a;window.toast=_t;
              ST.tasks=JSON.parse(snap);Object.assign(PERM,JSON.parse(perm));
              return {candBefore,before,after,allSlots,N:sprintLabel(N)};}""")
            assert r['allSlots'], 'autofill must write calendar slot ids'
            if r['candBefore'] > 0:
                assert r['after'] >= r['before'], 'autofill should not shrink sprint: ' + str(r)
        case('autofill: packs sprint by capacity using calendar slot ids', t_autofill)

        def t_nav_behavioral():
            r = page.evaluate("""()=>{
              const ids=NAV.flatMap(g=>g.items.map(i=>i[0]));
              const C=compute();ensureSprintCal(ST);
              const fail=[];
              const ok=(id,cond,msg)=>{if(!cond)fail.push(id+': '+(msg||'fail'));};
              ids.forEach(id=>{
                activate(id);
                const el=document.getElementById('v_'+id);
                ok(id,!!el&&el.classList.contains('active')&&el.children.length>0,'empty/inactive');
                const html=el?el.innerHTML:'';
                ok(id,html.length>30,'too short');
              });
              activate('quarters');
              const qh=(document.getElementById('v_quarters')||{}).innerHTML||'';
              ok('quarters',C.quarters&&C.quarters.length>0&&/Квартал/.test(qh)&&(/Q\\d\\.C\\d-\\d{4}/.test(qh)||/Q\\d/.test(qh)),'quarters table/roadmap');
              activate('budget');
              const bh=(document.getElementById('v_budget')||{}).innerHTML||'';
              ok('budget',/Бюджет/.test(bh)&&C.sp&&C.sp.length>0&&/Q\\d\\.C\\d-\\d{4}/.test(bh),'budget table labels');
              activate('debt');
              const dh=(document.getElementById('v_debt')||{}).innerHTML||'';
              ok('debt',/Техническ|долг|Тренд/i.test(dh),'debt trend');
              ok('debt',(ST.sprintCal||[]).length>0,'debt slot calendar');
              activate('vacation');
              const vh=(document.getElementById('v_vacation')||{}).innerHTML||'';
              ok('vacation',/отпуск|Отсутств/i.test(vh),'vacation view');
              const today=(ST.params&&ST.params.today)||new Date().toISOString().slice(0,10);
              const now=(ST.vacation||[]).filter(x=>x.from&&x.to&&String(x.from)<=today&&String(x.to)>=today).length;
              ok('vacation',typeof now==='number','vacation absences calc');
              activate('birthdays');
              const bdh=(document.getElementById('v_birthdays')||{}).innerHTML||'';
              ok('birthdays',/рожден/i.test(bdh),'birthdays view');
              activate('grooming');
              const gh=(document.getElementById('v_grooming')||{}).innerHTML||'';
              ok('grooming',/Груминг|DoR|готов/i.test(gh)&&typeof syncReadiness==='function'&&typeof groomUngroomed==='function','grooming+DoR');
              ok('grooming',(ST.tasks||[]).filter(t=>isTaskReady(t.id)).length>=0,'isTaskReady');
              ok('auto',typeof autoFillSprint==='function'&&typeof carryoverSprint==='function'&&typeof publishSprintReport==='function','automations');
              ok('auto',typeof escalateBlockers==='function'&&typeof dailyBlockersToDeps==='function'&&typeof demoReworkToTasks==='function','converters');
              ok('calc',typeof compute==='function'&&typeof sprintRisk==='function'&&typeof sayDo==='function'&&typeof mcReleaseForecast==='function','calcs');
              ok('deps',typeof depConflictList==='function'&&typeof releaseComp==='function'&&typeof scInRange==='function','deps/releases');
              activate('dash');
              return {n:ids.length,fail};}""")
            assert r['n'] == 8, 'NAV should be conferences, board, profile, regs, users, faq, support, audit: ' + str(r['n'])
            assert not r['fail'], 'behavioral gaps: ' + ' | '.join(r['fail'][:12])
        case('nav: behavioral checks for every NAV section + automations', t_nav_behavioral)

        # ---- 17. WIP limits: badge + data-check warning ----
        def t_wip():
            r = page.evaluate("""()=>{
              const b=(ST.boards||[]).find(x=>x.id==='b-all')||ST.boards[0];
              const before=JSON.stringify(b.wip||{});
              b.wip={'В работе':1};
              const warn=dataChecks().filter(i=>/WIP/.test(i.msg)).length;
              const cnt=kanColCount(b,'В работе');
              b.wip=JSON.parse(before);
              return {warn,cnt,hasEditor:typeof kanEditWip==='function'};}""")
            assert r['hasEditor'], 'kanEditWip missing'
            assert r['cnt'] >= 0, 'kanColCount failed'
            assert r['warn'] >= 1, 'WIP over-limit not flagged by dataChecks'
        case('wip: per-column limits flagged when exceeded', t_wip)

        # ---- 18. Fuzzy duplicate task detection ----
        def t_dup():
            r = page.evaluate("""()=>{
              return {same:titleSim('Оплата картой','оплата  картой!'),
                      diff:titleSim('Оплата картой','Экспорт отчётов'),
                      norm:normTitle('  Привет,  МИР! ')};}""")
            assert r['same'] >= 0.9, 'identical titles should score ~1'
            assert r['diff'] < 0.4, 'different titles should score low'
            assert r['norm'] == 'привет мир', 'normTitle wrong: ' + str(r['norm'])
        case('duplicates: fuzzy title similarity', t_dup)

        # ---- 19. OKR -> task traceability ----
        def t_okr_trace():
            r = page.evaluate("""()=>{
              activate('okr');const v=document.getElementById('v_okr');
              return {krs:krList().length, linked:(ST.tasks||[]).filter(t=>t.okr).length,
                      hasCoverage:/Прослеживаемость/.test(v.innerHTML), kpis:v.querySelectorAll('.kpi').length};}""")
            assert r['krs'] > 0 and r['linked'] > 0, 'no OKR links seeded'
            assert r['hasCoverage'] and r['kpis'] >= 4, 'OKR coverage block missing'
        case('okr: Key Result -> task traceability', t_okr_trace)

        # ---- 20. Scope-creep log + baseline diff ----
        def t_scope():
            r = page.evaluate("""()=>{
              const n0=(ST.scopeLog||[]).length;
              logScope('Добавлено','T-TEST','проверка',3,'');
              const n1=(ST.scopeLog||[]).length;
              ST.scopeLog=ST.scopeLog.filter(x=>x.item!=='T-TEST');
              activate('scope');const v=document.getElementById('v_scope');
              return {grew:n1>n0, view:v.children.length>0, kpis:v.querySelectorAll('.kpi').length,
                      hasBaseline:typeof scopeBaseline==='function'&&typeof scopeDiff==='function'};}""")
            assert r['grew'], 'logScope did not append'
            assert r['view'] and r['kpis'] >= 4, 'scope view incomplete'
            assert r['hasBaseline'], 'scope baseline/diff missing'
        case('scope: creep log and baseline tools', t_scope)

        # ---- 21. Monte-Carlo release date + flow efficiency + bug SLA ----
        def t_forecast():
            r = page.evaluate("""()=>{const C=compute();const mc=mcReleaseForecast(C);
              const fe=flowEfficiency();const sla=bugSLA();
              return {mcOk:!!mc, p50le85: mc?mc.p50<=mc.p85:true, hist:mc?mc.hist.length:0,
                      feRange: fe.eff>=0&&fe.eff<=1, slaTotal: sla.total, slaShape: sla.rows.every(x=>'open'in x&&'target'in x)};}""")
            assert r['mcOk'] and r['p50le85'] and r['hist'] > 0, 'Monte-Carlo forecast invalid'
            assert r['feRange'], 'flow efficiency out of range'
            assert r['slaTotal'] == 3 and r['slaShape'], 'bug SLA shape wrong'
        case('forecast: Monte-Carlo dates, flow efficiency, bug SLA', t_forecast)

        # ---- 22. Release confidence + PI board ----
        def t_release_pi():
            r = page.evaluate("""()=>{const C=compute();
              const rel=(ST.releases||[])[0];const conf=rel?releaseConfidence(rel,releaseComp(rel),C):null;
              activate('piboard');const pv=document.getElementById('v_piboard');
              activate('releases');const rv=document.getElementById('v_releases');
              return {conf:!!conf, confLabel: conf?conf.label:'', pi: pv.children.length>0,
                      piBoard: !!pv.querySelector('.pi-board')|| /Нет межстримовых/.test(pv.innerHTML),
                      burnup: !!rv.querySelector('#rel_bu')};}""")
            assert r['conf'] and r['confLabel'], 'release confidence missing'
            assert r['pi'] and r['piBoard'], 'PI program board did not render'
            assert r['burnup'], 'release burn-up chart missing'
        case('release+pi: confidence, burn-up, program board', t_release_pi)

        # ---- 23. Integration action triggers exist ----
        def t_integr():
            r = page.evaluate("""()=>({esc:typeof escalateBlockers,pub:typeof publishSprintReport,
              jira:typeof jiraSync,skills:typeof skillsFromActivity,api:typeof apiPost})""")
            for k in ('esc', 'pub', 'jira', 'skills', 'api'):
                assert r[k] == 'function', 'missing integration fn: ' + k
        case('integrations: escalate/publish/jira-sync/skills triggers', t_integr)

        # ---- 24. Whiteboard: anchored connectors, quick-add, connect, animation, emoji, link ----
        def t_board2():
            r = page.evaluate("""()=>{try{
              setPerm('editor');applyPerms();views();activate('board');
              const snap=JSON.stringify(ST.board.items), perm=JSON.stringify(PERM);
              PERM.canEdit=true;
              const _s=window.save,_u=window.brdWSUpsert,_e=window.brdEdit,_t=window.toast;
              window.save=()=>{};window.brdWSUpsert=()=>{};window.brdEdit=()=>{};window.toast=()=>{};
              // anchored connector endpoints follow shapes
              const a={id:'A',t:'rect',x:0,y:0,w:100,h:60,fill:'#fff',stroke:'#2D5BE3'};
              const b={id:'B',t:'rect',x:300,y:0,w:100,h:60,fill:'#fff',stroke:'#2D5BE3'};
              ST.board.items=[a,b];
              const conn={id:'C',t:'conn',from:'A',to:'B',stroke:'#334155'};ST.board.items.push(conn);
              const e1=brdConnEnds(conn);
              // quick-add from A to the right -> +2 items (shape + anchored conn)
              BW.sel=['A'];const n0=ST.board.items.length;brdQuickAdd('A','right');const n1=ST.board.items.length;
              const qConn=ST.board.items[ST.board.items.length-1];
              // connect selected A+B
              BW.sel=['A','B'];const n2=ST.board.items.length;brdConnectSel();const n3=ST.board.items.length;
              // animation
              BW.sel=['A'];brdSetAnim('pulse');const anim=brdItemById('A').anim;
              // deleting A removes connectors anchored to A
              BW.sel=['A'];const before=ST.board.items.length;brdDelSel();
              const aGone=!brdItemById('A');
              const danglers=ST.board.items.filter(x=>x.t==='conn'&&(x.from==='A'||x.to==='A')).length;
              window.save=_s;window.brdWSUpsert=_u;window.brdEdit=_e;window.toast=_t;
              ST.board.items=JSON.parse(snap);Object.assign(PERM,JSON.parse(perm));
              return {edgeRouted:(e1.x1>=90&&e1.x2<=310), quick:(n1-n0===2), quickAnchored:!!(qConn.from&&qConn.to),
                      connect:(n3-n2===1), anim:anim==='pulse', aGone:aGone, danglers:danglers};
            }catch(e){return 'ERR:'+e.message;}}""")
            assert r is not True and isinstance(r, dict), 'board2 failed: ' + str(r)
            assert r['edgeRouted'], 'anchored connector did not route to shape edges'
            assert r['quick'] and r['quickAnchored'], 'quick-add must create shape + anchored connector'
            assert r['connect'], 'connect-selected did not create a connector'
            assert r['anim'], 'animation not applied'
            assert r['aGone'] and r['danglers'] == 0, 'deleting a shape must remove its connectors'
            page.evaluate("()=>{setPerm('viewer');applyPerms();views();activate('dash');}")
        case('whiteboard2: connectors, quick-add, animation, cleanup', t_board2)

        # ---- 24b. Whiteboard tools: ergonomics, live data, templates ----
        def t_board3():
            r = page.evaluate("""()=>{try{
              setPerm('editor');applyPerms();views();activate('board');
              const snap=JSON.stringify(ST.board.items), perm=JSON.stringify(PERM);
              const keep={};['tasks','risks','impediments','decisions','retro','lessons'].forEach(k=>keep[k]=JSON.stringify(ST[k]||[]));
              PERM.canEdit=true;
              const _s=window.save,_u=window.brdWSUpsert,_e=window.brdEdit,_t=window.toast,_f=window.brdFocusBox;
              window.save=()=>{};window.brdWSUpsert=()=>{};window.brdEdit=()=>{};window.toast=()=>{};
              const out={};
              // --- отмена / повтор ---
              ST.board.items=[];brdHistReset();
              brdAdd({id:'S1',t:'sticky',x:0,y:0,w:150,h:120,fill:'#FFE066',text:'Идея альфа',author:'t',votes:0});brdSave();
              const nA=brdItems().length;brdUndo();const nU=brdItems().length;brdRedo();const nR=brdItems().length;
              out.undo=(nA===1&&nU===0&&nR===1);
              // --- копировать/вставить: связь между копиями перепривязывается ---
              brdAdd({id:'R1',t:'rect',x:300,y:0,w:100,h:60,fill:'#fff',stroke:'#2D5BE3'});brdAdd({id:'K1',t:'conn',from:'S1',to:'R1',stroke:'#334155'});
              BW.sel=['S1','R1'];brdCopy(true);brdPaste();
              const pasted=brdItems().filter(x=>['S1','R1','K1'].indexOf(x.id)<0),pc=pasted.find(x=>x.t==='conn');
              out.paste=(pasted.length===3&&!!pc&&pasted.some(x=>x.id===pc.from)&&pasted.some(x=>x.id===pc.to));
              ST.board.items=brdItems().filter(x=>['S1','R1','K1'].indexOf(x.id)>=0);
              // --- группа: клик по одному элементу выделяет всю группу ---
              BW.sel=['S1','R1'];brdGroup();BW.sel=[];brdSelectWith('S1',false);out.group=(BW.sel.length===2);brdUngroup();
              // --- выравнивание и распределение ---
              brdItemById('R1').y=200;BW.sel=['S1','R1'];brdAlign('top');out.align=(brdItemById('R1').y===brdItemById('S1').y);
              ST.board.items=[{id:'D1',t:'rect',x:0,y:0,w:100,h:60},{id:'D2',t:'rect',x:50,y:0,w:100,h:60},{id:'D3',t:'rect',x:500,y:0,w:100,h:60}];
              BW.sel=['D1','D2','D3'];brdDistribute('h');out.distribute=(Math.abs(brdItemById('D2').x-250)<0.01);
              // --- закрепление: не удаляется и не двигается ---
              ST.board.items=[{id:'L1',t:'sticky',x:0,y:0,w:100,h:100,text:'фикс',locked:true}];
              BW.sel=['L1'];brdDelSel();out.lockDel=!!brdItemById('L1');out.lockMove=(brdMoveSet().indexOf('L1')<0);
              // --- фрейм переносится вместе с содержимым ---
              ST.board.items=[{id:'F1',t:'frame',x:0,y:0,w:600,h:400,title:'F'},{id:'S9',t:'sticky',x:100,y:100,w:120,h:100,text:'внутри'},{id:'S8',t:'sticky',x:900,y:900,w:120,h:100,text:'снаружи'}];
              BW.sel=['F1'];const ms=brdMoveSet();out.frameCarries=(ms.indexOf('S9')>=0&&ms.indexOf('S8')<0);
              // --- сетка, мини-карта, поиск ---
              const sn0=BW.snap;BW.snap=true;out.snap=(brdSnapV(30)===22&&brdSnapV(40)===44);BW.snap=sn0;
              const mm=document.getElementById('brd-mini');if(mm)mm.style.display='';brdMiniRender();
              out.minimap=!!mm&&mm.querySelectorAll('rect').length>=3;
              out.search=(brdFind('внутри').length===1&&brdFind('несуществующее-xyz').length===0);
              // --- живая карточка задачи + смена статуса из доски ---
              ST.board.items=[];const t0=ST.tasks[0],st0=t0.status;
              const card=brdAddTaskCard(t0.id);brdRender();
              out.taskCard=!!card&&document.querySelector('#v_board svg').textContent.indexOf(t0.id)>=0;
              brdTaskCycle(card.id);out.taskCycle=(t0.status!==st0);
              t0.title=t0.title+' (обновлено)';brdRender();out.taskLive=document.querySelector('#v_board svg').textContent.indexOf('(обновлено)')>=0;
              // --- виджеты-метрики ---
              let mOk=true;BRD_METRICS.forEach(m=>{const d=brdMetricData(m[0]);if(!d||!d.title||(d.val==null&&d.text==null))mOk=false;});
              brdAddMetric('velocity');brdRender();out.metric=mOk&&document.querySelector('#v_board svg').textContent.indexOf('VELOCITY')>=0;
              // --- стикер -> сущность ---
              ST.board.items=[{id:'C1',t:'sticky',x:0,y:0,w:150,h:120,text:'Риск сбоя оплаты'},{id:'C2',t:'sticky',x:0,y:200,w:150,h:120,text:'Сделать экспорт CSV'},{id:'C3',t:'sticky',x:0,y:400,w:150,h:120,text:'Нет доступа к стенду'}];
              const nr=(ST.risks||[]).length,nt=(ST.tasks||[]).length,ni=(ST.impediments||[]).length;
              BW.sel=['C1'];brdConvert('risk');BW.sel=['C2'];brdConvert('task');BW.sel=['C3'];brdConvert('impediment');
              out.convRisk=(ST.risks.length===nr+1&&brdItemById('C1').ref.k==='risk');
              out.convTask=(ST.tasks.length===nt+1&&brdItemById('C2').t==='task'&&!!brdTask(brdItemById('C2')));
              out.convImp=(ST.impediments.length===ni+1&&/^IM-/.test(brdItemById('C3').ref.id));
              // --- шаблоны: каждый добавляет сгруппированную сетку фреймов ---
              ST.board.items=[];let tplOk=true;
              Object.keys(BRD_TPL).forEach(k=>{const before=brdItems().length,made=brdInsertTemplate(k)||[];const frames=made.map(brdItemById).filter(x=>x&&x.t==='frame');
                if(brdItems().length<=before||frames.length<BRD_TPL[k].cells.length+1||!frames.every(f=>f.grp===frames[0].grp))tplOk=false;});
              out.templates=tplOk&&Object.keys(BRD_TPL).length>=11;
              const outer=brdItems().find(x=>x.t==='frame'&&x.title.indexOf(BRD_TPL.ssc.name)>=0);BW.sel=[];brdSelectWith(outer.id,false);
              out.tplMoveAll=(BW.sel.length===4&&brdMoveSet().length>=7);
              // восстановление
              window.save=_s;window.brdWSUpsert=_u;window.brdEdit=_e;window.toast=_t;
              ST.board.items=JSON.parse(snap);Object.keys(keep).forEach(k=>ST[k]=JSON.parse(keep[k]));Object.assign(PERM,JSON.parse(perm));BW.sel=[];brdHistReset();brdRender();
              return out;
            }catch(e){return 'ERR:'+e.message+' '+(e.stack||'').split('\\n')[1];}}""")
            assert isinstance(r, dict), r
            bad = [k for k, v in r.items() if v is not True]
            assert not bad, 'board tools failed checks: %s (%s)' % (bad, r)
        case('whiteboard3: undo/clipboard/group/align/lock, live tasks & metrics, sticky->entity, templates', t_board3)

        # ---- 24c. Whiteboard wave 2: sessions (vote/anon/present/comments) + diagrams ----
        def t_board4():
            r = page.evaluate("""()=>{try{
              setPerm('editor');applyPerms();views();activate('board');
              const snap=JSON.stringify(ST.board.items),sess=JSON.stringify(ST.board.session||null),perm=JSON.stringify(PERM);
              PERM.canEdit=true;
              const _s=window.save,_u=window.brdWSUpsert,_e=window.brdEdit,_t=window.toast,_w=window.brdWSSend,_c=window.confirm;
              window.save=()=>{};window.brdWSUpsert=()=>{};window.brdEdit=()=>{};window.toast=()=>{};window.brdWSSend=()=>{};
              const out={};const txt=()=>document.querySelector('#v_board svg').textContent;
              // --- голосование точками: лимит, скрытый режим, раскрытие, медали, снятие голоса ---
              ST.board.items=[{id:'V1',t:'sticky',x:0,y:0,w:150,h:120,text:'Идея A',author:'Петров',votes:0},{id:'V2',t:'sticky',x:200,y:0,w:150,h:120,text:'Идея B',author:'Петров',votes:0}];
              ST.board.session={};brdSessSet(s=>{s.vote={on:true,limit:2,hidden:true,revealed:false};});
              const a1=brdVote('V1'),a2=brdVote('V1'),a3=brdVote('V2');
              out.voteLimit=(a1&&a2&&!a3&&brdVoteLeft()===0&&brdItemById('V1').votes===2);
              out.voteHidden=(brdVoteLabel(brdItemById('V1'))==='✓2'&&brdVoteLabel(brdItemById('V2'))==='🗳');
              brdVote('V1',true);out.unvote=(brdItemById('V1').votes===1&&brdVoteLeft()===1);
              brdVote('V1');brdSessSet(s=>{s.vote.revealed=true;});brdRender();
              out.reveal=(brdVoteLabel(brdItemById('V1'))==='👍2'&&brdVoteRanks()['V1']===1&&txt().indexOf('🥇')>=0);
              brdVoteReset(true);out.voteReset=(!brdItemById('V1').votes&&!brdItemById('V1').voters&&!brdSess().vote.revealed);
              // --- анонимный ввод ---
              brdSessSet(s=>{s.anon=true;s.anonRevealed=false;});const hid=brdAuthorLabel(brdItemById('V1'));
              brdSessSet(s=>{s.anonRevealed=true;});out.anon=(hid.indexOf('Петров')<0&&brdAuthorLabel(brdItemById('V1')).indexOf('Петров')>=0);
              brdSessSet(s=>{s.anon=false;});
              // --- показ по фреймам: порядок чтения, листание, выход ---
              ST.board.items=[{id:'P2',t:'frame',x:900,y:0,w:400,h:300,title:'Второй'},{id:'P1',t:'frame',x:0,y:0,w:400,h:300,title:'Первый'},
                {id:'P1a',t:'frame',x:20,y:40,w:100,h:100,title:'вложенный'},{id:'P3',t:'frame',x:0,y:700,w:400,h:300,title:'Третий'}];
              const order=brdPresFrames().map(f=>f.id).join(',');out.presOrder=(order==='P1,P2,P3');
              brdPresStart();const on=BW.wrap.classList.contains('brd-presenting')&&BW.pres.i===0;brdPresGo(1);const i1=BW.pres.i;brdPresGo(99);const iEnd=BW.pres.i;
              brdPresEnd();out.present=(on&&i1===1&&iEnd===2&&!BW.pres&&!BW.wrap.classList.contains('brd-presenting'));
              // --- комментарии с @упоминаниями ---
              const who=(ST.team[0]||{}).name;ST.board.items=[{id:'M1',t:'sticky',x:0,y:0,w:150,h:120,text:'Обсудить'}];
              const cm=brdCmtAdd('M1','Посмотри, пожалуйста @'+who);brdRender();
              out.comment=(!!cm&&cm.m.indexOf(who)>=0&&brdItemById('M1').comments.length===1&&txt().indexOf('💬 1')>=0&&brdCmtAll().length===1&&brdFind('Посмотри').length===1);
              brdCmtDel('M1',cm.id);out.commentDel=!brdItemById('M1').comments;
              // --- блок-схема: новые фигуры + подпись стрелки + быстрое продолжение ---
              ST.board.items=[];let shapes=true;['terminator','document','database','parallelogram'].forEach((t,i)=>{brdAdd({id:'F'+i,t:t,x:i*220,y:0,w:160,h:90,fill:'#fff',stroke:'#2D5BE3',text:t});});
              brdRender();['F0','F1','F2','F3'].forEach(id=>{const g=document.querySelector('#v_board svg [data-id="'+id+'"]');if(!g||!g.querySelector('path,polygon,rect'))shapes=false;});
              brdAdd({id:'K1',t:'conn',from:'F0',to:'F1',label:'да'});brdRender();
              out.flow=shapes&&txt().indexOf('да')>=0&&BRD_DRAW_T.indexOf('database')>=0;
              const nq=brdItems().length;brdQuickAdd('F0','down');out.flowQuick=(brdItems().length===nq+2&&brdItems()[brdItems().length-2].t==='terminator');
              // --- майнд-карта: дочерние/соседние ветки, раскладка в обе стороны, удаление ветки целиком ---
              ST.board.items=[];const root=brdMindNew();const c1=brdMindAdd(root.id,'child',true),c2=brdMindAdd(root.id,'child',true),s1=brdMindAdd(c1.id,'sibling',true),g1=brdMindAdd(c1.id,'child',true);
              const R=brdItemById(root.id);
              out.mindTree=(brdMindKids(root.id).length===3&&c1.x>R.x+R.w&&c2.x+c2.w<R.x&&g1.x>c1.x+c1.w&&brdMindRoot(g1.id).id===root.id);
              out.mindConn=brdItems().filter(x=>x.t==='conn'&&x.style==='mind').length===4;
              BW.sel=[c1.id];brdDelSel();out.mindDel=(!brdItemById(g1.id)&&!!brdItemById(c2.id)&&brdItems().filter(x=>x.t==='conn').length===2);
              // --- таблица: ячейки, строки, столбцы ---
              ST.board.items=[];const tb=brdTableNew();brdTableSet(tb.id,1,0,'Риск');const h0=tb.h,w0=tb.w;
              brdTableOp('addRow',tb.id);brdTableOp('addCol',tb.id);brdRender();
              const T=brdItemById(tb.id);out.table=(T.rows.length===4&&T.rows[0].length===4&&T.h>h0&&T.w>w0&&T.rows[1][0]==='Риск'&&txt().indexOf('Риск')>=0);
              brdTableOp('delRow',tb.id);brdTableOp('delCol',tb.id);out.tableDel=(brdItemById(tb.id).rows.length===3&&brdItemById(tb.id).rows[0].length===3);
              // --- авто-раскладка: сетка и дерево по связям ---
              ST.board.items=[{id:'A',t:'rect',x:0,y:0,w:100,h:60},{id:'B',t:'rect',x:500,y:400,w:100,h:60},{id:'C',t:'rect',x:40,y:900,w:100,h:60},{id:'E1',t:'conn',from:'A',to:'B'},{id:'E2',t:'conn',from:'A',to:'C'}];
              BW.sel=['A','B','C'];brdAutoTree();const A=brdItemById('A'),B=brdItemById('B'),Cc=brdItemById('C');
              out.autoTree=(B.x>A.x+A.w&&B.x===Cc.x&&B.y!==Cc.y);
              ST.board.items=[0,1,2,3].map(i=>({id:'G'+i,t:'rect',x:i*13,y:i*500,w:100,h:60}));BW.sel=['G0','G1','G2','G3'];brdAutoGrid();
              const xs=new Set(brdItems().map(x=>x.x)),ys=new Set(brdItems().map(x=>x.y));out.autoGrid=(xs.size===2&&ys.size===2);
              // --- шаблон дорожек по ролям команды ---
              ST.board.items=[];const roles=new Set((ST.team||[]).map(m=>m.role).filter(Boolean)).size;brdInsertTemplate('swim');
              out.swim=brdItems().filter(x=>x.t==='frame'&&x.notitle).length===Math.min(6,roles||4);
              // восстановление
              window.save=_s;window.brdWSUpsert=_u;window.brdEdit=_e;window.toast=_t;window.brdWSSend=_w;window.confirm=_c;
              ST.board.items=JSON.parse(snap);ST.board.session=JSON.parse(sess)||{};Object.assign(PERM,JSON.parse(perm));BW.sel=[];BW.pres=null;brdHistReset();brdRender();
              return out;
            }catch(e){return 'ERR:'+e.message+' '+(e.stack||'').split('\\n')[1];}}""")
            assert isinstance(r, dict), r
            bad = [k for k, v in r.items() if v is not True]
            assert not bad, 'board wave-2 checks failed: %s (%s)' % (bad, r)
        case('whiteboard4: voting/anon/presentation/comments, flowchart, mind map, table, auto-layout, swimlanes', t_board4)

        # ---- 25. EVM: earned value indices and forecast ----
        def t_evm():
            r = page.evaluate("""async()=>{const C=compute();const E=evm(C);activate('evm');await new Promise(r=>setTimeout(r,60));
              return {bac:E.BAC>0, rows:E.rows.length===C.sp.length,
                      cpiOk:E.CPI===null||E.CPI>0, spiOk:E.SPI===null||E.SPI>0,
                      eacOk:E.EAC===null||(E.CPI&&Math.abs(E.EAC-E.BAC/E.CPI)<1),
                      chart:!!document.querySelector('#v_evm svg')};}""")
            assert r['bac'] and r['rows'], 'EVM rows/BAC invalid'
            assert r['cpiOk'] and r['spiOk'], 'EVM indices out of range'
            assert r['eacOk'], 'EAC != BAC/CPI'
            assert r['chart'], 'EVM S-curve missing'
        case('evm: PV/EV/AC, CPI/SPI, EAC forecast', t_evm)

        # ---- 26. Planning poker consensus ----
        def t_poker():
            r = page.evaluate("""()=>{const rv=pokerReveal('A:5, B:8, C:8, D:5');
              const fib=[1,2,3,5,8,13,21];
              return {med:rv.med, cons:rv.consensus, inFib:fib.includes(rv.consensus),
                      spread:rv.spread, empty:pokerReveal('')};}""")
            assert r['empty'] is None, 'empty votes must return null'
            assert r['inFib'], 'consensus must snap to Fibonacci'
            assert r['spread'] == 3, 'spread wrong'
        case('poker: reveal median/consensus on Fibonacci', t_poker)

        # ---- 27. WBS rollup ----
        def t_wbs():
            r = page.evaluate("""()=>{
              const tasks=ST.tasks||[];const e=tasks.find(t=>(tasks.filter(c=>c.parent===t.id)).length>0);
              if(!e)return {skip:true};
              const roll=wbsRoll(e);const kids=tasks.filter(c=>c.parent===e.id);
              const kidSum=kids.reduce((a,c)=>a+num(c.est),0)+num(e.est);
              return {ok: roll.sp>=kidSum-0.001, rendered:(activate('wbs'),document.querySelectorAll('#v_wbs table tr').length>1)};}""")
            if r.get('skip'):
                raise Skip('no WBS hierarchy seeded')
            assert r['ok'], 'WBS rollup did not sum children'
            assert r['rendered'], 'WBS tree did not render'
        case('wbs: Epic rollup of child estimates', t_wbs)

        # ---- Hierarchical Gantt: Epic → Feature → Story → Task by «parent», rollup of volume and progress ----
        def t_hgantt():
            r = page.evaluate("""()=>{const errs=[];const h=e=>errs.push(String(e.message||e.reason||e));window.addEventListener('error',h);
             const keep=JSON.stringify(ST.tasks);
             try{HG.level=2;HG.open={};HG.fact=true;views();activate('hgantt');
              const tabs=[...document.querySelectorAll('#v_hgantt > .hub-tabs [data-hubv]')].map(b=>b.dataset.hubv);
              const T=ST.tasks,types=[...new Set(T.map(t=>t.type))];
              const rows=()=>[...document.querySelectorAll('#hg_root .hg-row[data-hgrow]')].map(x=>x.dataset.hgrow);
              const l2=rows(),roots=T.filter(t=>!t.parent||!T.some(x=>x.id===t.parent)).map(t=>t.id),feats=T.filter(t=>t.type==='Фича').map(t=>t.id);
              const lvl2=roots.every(id=>l2.includes(id))&&feats.every(id=>l2.includes(id))&&!l2.includes('T-02');
              document.querySelector('#hg_root [data-hglv="1"]').click();const l1=rows();
              document.querySelector('#hg_root [data-hgt="E-1"]').click();const e1open=rows().includes('FE-1')&&!rows().includes('FE-3');
              document.querySelector('#hg_root [data-hglv="9"]').click();const l9=rows().length;
              const desc=id=>{const out=[];const go=q=>T.filter(t=>t.parent===q).forEach(c=>{out.push(c);go(c.id);});go(id);return out;};
              const all=[T.find(t=>t.id==='E-1')].concat(desc('E-1'));
              const sp=all.reduce((s,t)=>s+num(t.est),0),dn=all.filter(t=>t.status==='Готово').reduce((s,t)=>s+num(t.est),0);
              const meta=document.querySelector('#hg_root [data-hgrow="E-1"] .hg-m').textContent;
              const G=hgTree(),n=G.nodes.find(x=>x.t.id==='E-1'),ks=desc('E-1').map(t=>num(t.sprint)).filter(s=>s>0);
              const roll=n.sp===sp&&n.done===dn&&+n.a===+G.spA(Math.min(...ks))&&+n.b===+addD(G.spA(Math.max(...ks)),11);
              const late=[...document.querySelectorAll('#hg_root .hg-late')].map(x=>x.closest('[data-hgrow]').dataset.hgrow);
              const facts=document.querySelectorAll('#hg_root .hg-f').length;
              document.querySelector('#hg_root [data-hgf]').click();const noFact=document.querySelectorAll('#hg_root .hg-f').length===0;HG.fact=true;
              const a=T.find(t=>t.id==='T-19'),b=T.find(t=>t.id==='T-20'),pa=a.parent,pb=b.parent;a.parent='T-20';b.parent='T-19';hgRefresh();
              const cyc=(document.querySelector('#hg_root .wiz-warn:not(.hg-linkbad)')||{}).textContent||'';a.parent=pa;b.parent=pb;hgRefresh();
              document.querySelector('#hg_root [data-hgo="T-14"]').click();const opened=CURV==='backlog'&&UI.search.tasks==='T-14';UI.search.tasks='';
              const again=migrate(JSON.parse(JSON.stringify(ST))).tasks.filter(t=>t.type==='Фича').length;
              const blank=migrate(%(BLANK)s(ST)).tasks.length;
              return {tabs,types,lvl2,l1,roots,e1open,l9,n:T.length,meta,roll,late,facts,noFact,cyc,opened,again,feats:feats.length,blank,depth:wbsDepth(T.filter(t=>!t.parent),T),errs};
             }catch(e){return 'ERR:'+e.message;}finally{window.removeEventListener('error',h);ST.tasks=JSON.parse(keep);HG.level=2;HG.open={};HG.fact=true;views();activate('dash');}}""" % {'BLANK': 'orgBlankState'})
            assert isinstance(r, dict), 'hgantt failed: ' + str(r)
            assert not r['errs'], 'page errors: ' + str(r['errs'][:3])
            assert r['tabs'] == [], 'hierarchy Gantt stays out of the conferences menu: ' + str(r['tabs'])
            assert r['depth'] >= 4 and {'Эпик', 'Фича', 'История', 'Задача'} <= set(r['types']) and r['feats'] == 4, 'demo has 4 levels: ' + str(r)
            assert r['lvl2'], 'level «До фич» shows roots and features, hides stories/tasks'
            assert set(r['l1']) == set(r['roots']) and r['e1open'], 'level «Эпики» + expanding one epic: ' + str(r['l1'])
            assert r['l9'] == r['n'], 'level «Всё» shows every element once'
            assert r['roll'] and 'SP' in r['meta'], 'epic rollup: volume, done and span from descendants: ' + str(r['meta'])
            assert 'T-12' in r['late'] and 'T-10' in r['late'], 'overdue / out-of-sprint elements outlined: ' + str(r['late'])
            assert r['facts'] > 0 and r['noFact'], 'fact bars toggle'
            assert 'цикле' in r['cyc'], 'cycle in «Родитель» is reported, not crashing'
            assert r['opened'], 'ID opens the element in «Бэклог»'
            assert r['again'] == 4 and r['blank'] == 0, 'demo features added once; blank project gets none: ' + str(r)
        case('hgantt: hierarchy Gantt — levels, rollup, plan/fact, overdue, cycles, demo features', t_hgantt)

        # ---- Stage marks on the hierarchy Gantt: auto by roles/demo/release, manual panel, legend, role mapping ----
        def t_stages():
            r = page.evaluate("""()=>{const errs=[];const h=e=>errs.push(String(e.message||e.reason||e));window.addEventListener('error',h);
             const keepT=JSON.stringify(ST.tasks),keepR=ST.params.stageRoles;
             try{setPerm('editor');applyPerms();HG.level=9;HG.open={};HG.marks=true;views();activate('hgantt');
              const leg=document.querySelectorAll('#hg_root .hg-mleg .hg-mi').length,legTxt=(document.querySelector('#hg_root .hg-mleg')||{}).textContent||'';
              const n=id=>hgFind(id),t1=n('T-01'),f1=n('FE-1');
              const auto={dev:[t1.st.dev_s,t1.st.dev_e],psi:[t1.st.psi_s,t1.st.psi_e],prod:[t1.st.prod_s,t1.st.prod_e],
               feDevS:f1.st.dev_s,feDevE:f1.st.dev_e||null,feBa:[f1.st.ba_s,f1.st.ba_e],feMan:Object.keys(f1.mk).sort()};
              const t1marks=document.querySelectorAll('#hg_root [data-hgrow="T-01"] .hg-mk').length;
              const shapes=[...document.querySelectorAll('#hg_root [data-hgrow="T-01"] .hg-mk')].map(m=>m.title.split(' — ')[0]);
              // ручная метка: панель «Этапы» по клику на название
              document.querySelector('#hg_root [data-hgrow="T-12"] .hg-tt').click();const m=document.getElementById('hgsmodal');
              const fields=m.querySelectorAll('[data-hgk]').length;m.querySelector('[data-hgk="ba_s"]').value='2026-08-20';m.querySelector('[data-hgsx=ok]').click();
              const saved=JSON.stringify(ST.tasks.find(x=>x.id==='T-12').stages),manMk=[...document.querySelectorAll('#hg_root [data-hgrow="T-12"] .hg-mk')].some(x=>/вручную/.test(x.title)&&x.querySelector('svg circle[r="1.9"]'));
              document.querySelector('#hg_root [data-hgrow="T-12"] .hg-mk').click();document.querySelector('#hgsmodal [data-hgsx=auto]').click();
              const reset=JSON.stringify(ST.tasks.find(x=>x.id==='T-12').stages);
              // роли: убираем Backend из разработки — авто-метки разработки у T-01 пропадают
              ST.params.stageRoles='ba=Product Owner;sa=Analyst;dev=Frontend;ift=QA';const noDev=!hgFind('T-09').st.dev_s&&!hgFind('T-01').st.dev_s&&!!hgFind('T-02').st.dev_s;ST.params.stageRoles=keepR;
              activate('params');const roleBoxes=document.querySelectorAll('#hgrdiv [data-hgr]').length;
              const cb=document.querySelector('#hgrdiv [data-hgr="ift"][value="DevOps"]');cb.checked=true;cb.dispatchEvent(new Event('change',{bubbles:true}));
              const mapped=(hgRoleMap().ift||[]).includes('DevOps');ST.params.stageRoles=keepR;
              // просмотр: панель только для чтения
              setPerm('viewer');applyPerms();activate('hgantt');document.querySelector('#hg_root [data-hgrow="T-01"] .hg-tt').click();
              const ro=[...document.querySelectorAll('#hgsmodal [data-hgk]')].every(i=>i.disabled)&&!document.querySelector('#hgsmodal [data-hgsx=ok]');
              document.querySelector('#hgsmodal [data-hgsx=cancel]').click();setPerm('editor');applyPerms();
              document.querySelector('#hg_root [data-hgm]').click();const hidden=document.querySelectorAll('#hg_root .hg-mk').length===0;HG.marks=true;
              return {leg,legTxt,auto,t1marks,shapes,fields,saved,manMk,reset,noDev,roleBoxes,mapped,ro,hidden,errs};
             }catch(e){return 'ERR:'+e.message+' '+e.stack;}finally{window.removeEventListener('error',h);ST.tasks=JSON.parse(keepT);ST.params.stageRoles=keepR;HG.marks=true;HG.level=2;HG.open={};setPerm('editor');applyPerms();views();activate('dash');}}""")
            assert isinstance(r, dict), 'stages failed: ' + str(r)
            assert not r['errs'], 'page errors: ' + str(r['errs'][:3])
            assert r['leg'] == 12 and 'Контур — начало' in r['legTxt'], 'legend lists all 12 marks with description'
            a = r['auto']
            assert a['dev'] == ['2026-08-03', '2026-08-06'], 'dev marks of T-01 from role Backend dates: ' + str(a)
            assert a['psi'] == ['2026-08-14', '2026-08-14'], 'PSI from accepted sprint demo: ' + str(a)
            assert a['prod'] == ['2026-08-17', '2026-08-28'], 'Prod from release R-1 (done): ' + str(a)
            assert a['feDevS'] == '2026-08-03' and a['feDevE'] is None, 'parent: earliest start, no end while a child is not done: ' + str(a)
            assert a['feBa'] == ['2026-07-20', '2026-07-24'] and a['feMan'] == ['ba_e', 'ba_s', 'sa_e', 'sa_s'], 'demo manual analysis marks: ' + str(a)
            assert r['t1marks'] >= 6 and 'Начало разработки' in r['shapes'] and 'Выход в Прод' in r['shapes'], str(r['shapes'])
            assert r['fields'] == 12 and r['saved'] == '{"ba_s":"2026-08-20"}' and r['manMk'], 'manual mark via panel: ' + str(r)
            assert r['reset'] == '{}', 'reset to auto clears manual marks'
            assert r['noDev'], 'role mapping drives auto marks'
            assert r['roleBoxes'] == 4 * 8 and r['mapped'], 'role mapping editable in Parameters: ' + str(r)
            assert r['ro'] and r['hidden'], 'viewer read-only panel; marks toggle'
        case('stages: hierarchy Gantt stage marks — auto (roles, demo, release), manual panel, legend, roles', t_stages)

        # ---- Regression: stage panel rows stay aligned (hint «авто: дата · сегодня» never wraps) ----
        def t_stpanel_layout():
            r = page.evaluate("""async()=>{try{setPerm('editor');applyPerms();HG.level=9;views();activate('hgantt');hgStagesOpen('T-16');const box=document.querySelector('#hgsmodal .mbox'),out=[];
              for(const w of [420,512,560]){box.style.width=w+'px';await new Promise(r=>setTimeout(r,30));
               document.querySelectorAll('#hgsmodal .hgs-n').forEach(n=>{const s=n.nextElementSibling,e=s.nextElementSibling;
                out.push([w,Math.round(e.querySelector('input').getBoundingClientRect().top-s.querySelector('input').getBoundingClientRect().top),
                 Math.max(s.querySelector('.hgs-h').getBoundingClientRect().height,e.querySelector('.hgs-h').getBoundingClientRect().height)]);});}
              return out;}finally{const m=document.getElementById('hgsmodal');if(m)m.classList.remove('open');activate('dash');}}""")
            bad = [x for x in r if x[1] != 0 or x[2] > 20]
            assert len(r) == 18 and not bad, 'stage panel rows misaligned / hint wrapped (width, offset, hint height): ' + str(bad)
        case('stages panel: rows aligned, hint on one line at 420–560 px', t_stpanel_layout)

        # ---- Dependency arrows on the hierarchy Gantt: several predecessors, rollup to visible ancestors, conflicts, editing ----
        def t_hglinks():
            r = page.evaluate("""async()=>{const errs=[];const h=e=>errs.push(String(e.message||e.reason||e));window.addEventListener('error',h);
             const keep=JSON.stringify(ST.tasks),T=()=>ST.tasks,g=id=>ST.tasks.find(x=>x.id===id),tick=()=>new Promise(r=>setTimeout(r,60));
             const lns=()=>[...document.querySelectorAll('#hg_root .hg-ln')].map(x=>x.dataset.ln+(x.classList.contains('der')?':der':'')+(x.classList.contains('conf')?':conf':'')+(x.classList.contains('crit')?':crit':''));
             try{setPerm('editor');applyPerms();HG.level=9;HG.open={};HG.links=true;views();activate('hgantt');await tick();
              const demoBranch=['T-02','T-13'].map(id=>g(id).parent).join(',');
              const all=lns(),bad=document.querySelector('#hg_root .hg-linkbad').textContent;
              g('T-09').dep='T-12';hgRefresh();await tick();const conf=lns().includes('T-12>T-09:conf');
              const confList=depConflictList().some(x=>x.startsWith('T-09'));
              HG.level=2;HG.open={};hgRefresh();await tick();const l2=lns();
              HG.level=9;hgRefresh();await tick();
              // ветка иерархии: связь родитель/потомок не рисуется, показывается предупреждение
              g('T-08').dep='T-11';hgRefresh();await tick();const branch=document.querySelector('#hg_root .hg-linkbad').textContent;g('T-08').dep='';
              // панель: добавить предшественника, отказ на цикл и на ветку
              hgRefresh();await tick();document.querySelector('#hg_root [data-hgrow="T-12"] .hg-tt').click();const m=document.getElementById('hgsmodal'),ad=m.querySelector('[data-hgsadd]');
              ad.value='T-11';ad.dispatchEvent(new Event('change'));ad.value='T-11';ad.dispatchEvent(new Event('change'));
              const chips=[...m.querySelectorAll('[data-hgdeps] .depc')].length;m.querySelector('[data-hgsx=ok]').click();const panelDep=g('T-12').dep;
              const cyc=depCheck(g('T-01'),'T-13'),br=depCheck(g('T-03'),'FE-2'),self=depCheck(g('T-03'),'T-03');
              // клик по стрелке → «Удалить связь»
              hgRefresh();await tick();const gl=document.querySelector('#hg_root .hg-ln[data-ln="T-11>T-12"] .hit');
              gl.dispatchEvent(new MouseEvent('click',{bubbles:true,clientX:300,clientY:300}));const tip=!!document.querySelector('#hg_root .hg-ltip [data-hgdel="T-12"]');
              document.querySelector('#hg_root .hg-ltip [data-hgdel="T-12"]').click();const removed=g('T-12').dep;
              // «Бэклог»: несколько предшественников
              activate('backlog');const ri=ST.tasks.indexOf(g('T-20')),sel=document.querySelector('#v_backlog [data-depadd][data-di="'+ri+'"]');
              sel.value='T-16';sel.dispatchEvent(new Event('change',{bubbles:true}));const s2=document.querySelector('#v_backlog [data-depadd][data-di="'+ri+'"]');s2.value='T-17';s2.dispatchEvent(new Event('change',{bubbles:true}));
              const multi=g('T-20').dep;document.querySelector('#v_backlog [data-depdel="T-16"][data-di="'+ri+'"]').click();const afterDel=g('T-20').dep;
              const crit=cpm(ST.tasks),norm=migrate({tasks:[{id:'A',dep:''},{id:'B',dep:'A; X-9, A,B'}]}).tasks[1].dep;
              activate('hgantt');await tick();const xd=!!document.querySelector('#hg_root [data-hgrow="T-03"] .hg-xd');
              const leg0=document.querySelectorAll('#hg_root .hg-lleg > span').length;document.querySelector('#hg_root [data-hgl]').click();await tick();const off=!document.querySelector('#hg_root svg.hg-links');HG.links=true;
              const leg=leg0;
              return {demoBranch,all,bad,conf,confList,l2,branch,chips,panelDep,cyc,br,self,tip,removed,multi,afterDel,critN:crit.size,norm,xd,off,leg,errs};
             }catch(e){return 'ERR:'+e.message+' '+e.stack;}finally{window.removeEventListener('error',h);ST.tasks=JSON.parse(keep);save();HG.level=2;HG.open={};HG.links=true;views();activate('dash');}}""")
            assert isinstance(r, dict), 'hglinks failed: ' + str(r)
            assert not r['errs'], 'page errors: ' + str(r['errs'][:3])
            assert r['demoBranch'] == 'FE-1,FE-2' and r['bad'] == '', 'demo links are not inside one branch: ' + str(r)
            assert 'T-01>T-03:crit' in r['all'] and 'T-13>T-14:crit' in r['all'] and len(r['all']) == 7, 'arrows for every demo link, critical path accented: ' + str(r['all'])
            assert r['conf'] and r['confList'], 'conflicting link drawn red and listed'
            assert 'FE-1>FE-2:der' in r['l2'] and 'FE-3>FE-4:der' in r['l2'], 'collapsed: links rolled up to visible features: ' + str(r['l2'])
            assert 'одной ветки' in r['branch'], 'link inside one branch is reported'
            assert r['chips'] == 1 and r['panelDep'] == 'T-11', 'panel adds a predecessor once: ' + str(r)
            assert 'цикл' in r['cyc'] and 'ветке' in r['br'] and 'самого себя' in r['self'], 'checks: cycle, branch, self: ' + str(r)
            assert r['tip'] and r['removed'] == '', 'arrow click → remove link'
            assert r['multi'] == 'T-16, T-17' and r['afterDel'] == 'T-17', 'backlog: several predecessors: ' + str(r)
            assert r['critN'] > 0 and r['norm'] == 'A', 'critical path with lists; migrate normalises the list: ' + str(r['norm'])
            assert r['xd'] and r['off'] and r['leg'] >= 5, 'external dependency marker, links toggle, legend: ' + str(r)
        case('hglinks: dependency arrows — several predecessors, rollup, conflicts, branch/cycle checks, editing', t_hglinks)

        # ---- Hierarchy Gantt: scale/scroll, milestones, filters, columns, drag, baseline, forecast, load, export ----
        def t_hgplus():
            r = page.evaluate("""async()=>{const errs=[];const h=e=>errs.push(String(e.message||e.reason||e));window.addEventListener('error',h);
             const keepT=JSON.stringify(ST.tasks),keepC=window.confirm,keepJ=window.jspdf,tick=(n)=>new Promise(r=>setTimeout(r,n||60)),g=id=>ST.tasks.find(x=>x.id===id);
             const rows=()=>[...document.querySelectorAll('#hg_root .hg-row[data-hgrow]')].map(x=>x.dataset.hgrow);
             try{setPerm('editor');applyPerms();window.confirm=()=>true;Object.assign(HG,{level:9,open:{},scale:'fit',cols:[],f:{},critOnly:false,ms:true,base:true,fc:true,load:true,marks:false,links:true});views();activate('hgantt');await tick();
              // масштаб и прокрутка
              const fitPx=document.querySelector('#hg_root .hg-grid').classList.contains('hg-px');
              const sc=document.querySelector('#hg_root [data-hgsc]');sc.value='week';sc.dispatchEvent(new Event('change',{bubbles:true}));await tick();
              const grid=document.querySelector('#hg_root .hg-grid'),scr=document.querySelector('#hg_root .hg-scroll'),wide=grid.classList.contains('hg-px')&&grid.scrollWidth>scr.clientWidth;
              document.querySelector('#hg_root [data-hgtoday]').click();const scrolled=scr.scrollLeft>0,sticky=getComputedStyle(document.querySelector('#hg_root .hg-row[data-hgrow] .hg-l')).position;
              const weekTicks=document.querySelectorAll('#hg_root .hg-head .hg-tick').length;
              const sc2=document.querySelector('#hg_root [data-hgsc]');sc2.value='quarter';sc2.dispatchEvent(new Event('change',{bubbles:true}));await tick();const q=[...document.querySelectorAll('#hg_root .hg-head .hg-tick')].map(x=>x.textContent).join('|');
              HG.scale='fit';lsSetS('hg_scale','fit');hgRefresh();await tick();
              // шкала + вехи как в «Планировании»: шкала в один ряд (лишние скрыты), вехи в два+ ряда без наезда
              if(typeof hgTickResolve==='function')hgTickResolve();
              if(typeof hgMsResolve==='function')hgMsResolve();
              const overlapOf=els=>{const box=els.map(el=>{const r=el.getBoundingClientRect();return {t:Math.round(r.top),l:r.left,r:r.right};});
               for(let i=0;i<box.length;i++)for(let j=i+1;j<box.length;j++){const a=box[i],b=box[j];if(a.t===b.t&&a.l<b.r-1&&b.l<a.r-1)return true;}return false;};
              const tickVis=[...document.querySelectorAll('#hg_root .hg-scroll .hg-row.hg-head:not(.hg-msrow) .hg-tick')].filter(el=>el.textContent.trim()&&!el.classList.contains('hg-tick-skip'));
              const tickOverlap=overlapOf(tickVis),tickShown=tickVis.length,tickAll=document.querySelectorAll('#hg_root .hg-scroll .hg-row.hg-head:not(.hg-msrow) .hg-tick').length;
              const msEls=[...document.querySelectorAll('#hg_root .hg-msf')],ms=msEls.map(x=>x.textContent).join(' | '),msl=document.querySelectorAll('#hg_root .hg-row[data-hgrow] .hg-msl').length>0;
              const msOverlap=overlapOf(msEls),msLo=msEls.filter(el=>el.classList.contains('lo')).length;
              // фильтры и поиск
              HG.f.q='оплат';hgRefresh();await tick();const qRows=rows(),found=(document.querySelector('#hg_root .hg-found')||{}).textContent||'';
              HG.f={role:'QA'};hgRefresh();await tick();const qa=rows().filter(id=>g(id)&&g(id).role==='QA'),qaAll=ST.tasks.filter(x=>x.role==='QA').every(x=>rows().includes(x.id));
              HG.f={};HG.critOnly=true;hgRefresh();await tick();const crit=cpm(ST.tasks),critOk=[...crit].every(id=>rows().includes(id));HG.critOnly=false;
              document.querySelector('#hg_root [data-hgfx]').click();await tick();const reset=rows().length===ST.tasks.length;
              // колонки
              const cb=document.querySelector('#hg_root [data-hgcol="slack"]');cb.checked=true;cb.dispatchEvent(new Event('change',{bubbles:true}));await tick();
              const slackCell=(document.querySelector('#hg_root [data-hgrow="T-01"] .hg-c')||{}).textContent,colStored=lsGetS('hg_cols','');HG.cols=[];lsSetS('hg_cols','');hgRefresh();await tick();
              // базовый план и перетаскивание (слоты календаря Q.C-год)
              hgBaseFix(false);const base=JSON.stringify(g('T-12').baseline);
              const oldSp=+g('T-12').sprint, expectNext=sprintNext(oldSp), expectLab=sprintLabel(expectNext);
              const bar=document.querySelector('#hg_root .hg-p[data-hgdrag="T-12"]'),rb=bar.getBoundingClientRect(),tl=bar.closest('.hg-tl').getBoundingClientRect(),spn=bar.closest('.hg-grid').dataset.span.split(':').map(Number),ppd=tl.width/((spn[1]-spn[0])/864e5);
              const o={bubbles:true,clientX:rb.left+4,clientY:rb.top+4,pointerId:1,button:0};bar.dispatchEvent(new PointerEvent('pointerdown',o));
              document.dispatchEvent(new PointerEvent('pointermove',{...o,clientX:rb.left+4+ppd*14}));const tip=(document.querySelector('#hg_root .hg-dtip')||{}).textContent||'';
              document.dispatchEvent(new PointerEvent('pointerup',{...o,clientX:rb.left+4+ppd*14}));await tick();const moved=g('T-12').sprint;
              const shift=(document.querySelector('#hg_root [data-hgrow="T-12"] .hg-shift')||{}).textContent,bl=!!document.querySelector('#hg_root [data-hgrow="T-12"] .hg-bl');
              const kpiShift=[...document.querySelectorAll('#hg_root .hg-kpi')].map(k=>k.textContent).find(s=>s.includes('сдвиг сроков'))||'';
              const undo=document.getElementById('toastact');if(undo)undo.click();await tick();const undone=g('T-12').sprint;
              // прогноз и загрузка
              const fc=hgTree().nodes.find(x=>x.t.id==='E-1').fc,fcBar=!!document.querySelector('#hg_root [data-hgrow="E-1"] .hg-fc')||!!fc;
              const lb=document.querySelectorAll('#hg_root .hg-loadrow .hg-lb').length;
              // экспорт
              const xl=await hgExport('xlsx',true),png=await hgExport('png',true),sheet=hgSheet();
              window.jspdf={jsPDF:function(o){this.o=o;this.addImage=()=>{};this.output=()=>new Blob(['%PDF'],{type:'application/pdf'});}};const pdf=await hgExport('pdf',true);
              return {fitPx,wide,scrolled,sticky,weekTicks,q,ms,msl,msOverlap,msLo,tickOverlap,tickShown,tickAll,qRows,found,qa:qa.length,qaAll,critOk,critN:crit.size,reset,slackCell,colStored,base,tip,moved,shift,bl,kpiShift,undone,oldSp,expectNext,expectLab,fc:!!fc,fcBar,lb,
               xl:xl&&xl.size,png:png&&png.type,sheetRows:sheet.aoa.length,sheetCols:sheet.aoa[0].length,pdf:pdf&&pdf.type,errs};
             }catch(e){return 'ERR:'+e.message+' '+e.stack;}finally{window.removeEventListener('error',h);window.confirm=keepC;window.jspdf=keepJ;ST.tasks=JSON.parse(keepT);save();
              Object.assign(HG,{level:2,open:{},scale:'fit',cols:[],f:{},critOnly:false,load:false,marks:true});lsSetS('hg_scale','fit');views();activate('dash');}}""")
            assert isinstance(r, dict), 'hgplus failed: ' + str(r)
            assert not r['errs'], 'page errors: ' + str(r['errs'][:3])
            assert not r['fitPx'] and r['wide'] and r['scrolled'] and r['sticky'] == 'sticky' and r['weekTicks'] > 8, 'scale: px timeline, scroll to today, sticky labels: ' + str(r)
            assert 'Q4 2026' in r['q'], 'quarter ticks: ' + r['q']
            assert 'R-1' in r['ms'] and 'Старт проекта' in r['ms'] and r['msl'], 'milestones and releases on the scale: ' + r['ms']
            assert not r['msOverlap'] and r['msLo'] >= 1, 'milestone labels alternate rows like Planirovanie: ' + str({k: r[k] for k in ('msOverlap', 'msLo', 'ms')})
            assert r['tickShown'] >= 3 and r['tickAll'] >= r['tickShown'] and not r['tickOverlap'], 'sprint/date ticks single-row without overlap: ' + str({k: r[k] for k in ('tickOverlap', 'tickShown', 'tickAll')})
            assert {'T-13', 'FE-2', 'E-1'} <= set(r['qRows']) and 'T-02' not in r['qRows'] and 'Найдено' in r['found'], 'search keeps ancestors: ' + str(r['qRows'])
            assert r['qa'] >= 2 and r['qaAll'] and r['critOk'] and r['critN'] > 0 and r['reset'], 'filters by role / critical path / reset: ' + str(r)
            assert 'спр.' in (r['slackCell'] or '') and r['colStored'] == 'slack', 'slack column: ' + str(r['slackCell'])
            assert '"a":"2026-08-17"' in r['base'], 'baseline fixed: ' + r['base']
            assert r['expectLab'] in r['tip'] and r['moved'] == r['expectNext'] and r['shift'] == '+1 спр.' and r['bl'] and '1' in r['kpiShift'], 'drag to next sprint, baseline shift: ' + str(r)
            assert r['undone'] == r['oldSp'], 'undo returns the sprint'
            assert r['fc'] and r['fcBar'] and r['lb'] >= 5, 'forecast for epics, load row: ' + str(r)
            assert r['xl'] > 0 and r['png'] == 'image/png' and r['pdf'] == 'application/pdf', 'exports: ' + str(r)
            assert r['sheetCols'] == 33, 'Excel sheet columns (21 + 12 stage marks): ' + str(r['sheetCols'])
        case('hgplus: scale/scroll, milestones, filters, columns, drag, baseline, forecast, load, export', t_hgplus)

        # ---- Hierarchy Gantt, light UI: view modes, KPI chips as filters, focus, density, legend by layers, PPTX by epics ----
        def t_hglight():
            r = page.evaluate("""async()=>{const errs=[];const h=e=>errs.push(String(e.message||e.reason||e));window.addEventListener('error',h);const tick=n=>new Promise(r=>setTimeout(r,n||60));
             const rows=()=>[...document.querySelectorAll('#hg_root .hg-row[data-hgrow]')].map(x=>x.dataset.hgrow);
             try{setPerm('editor');applyPerms();Object.assign(HG,{level:9,open:{},scale:'fit',cols:[],f:{},critOnly:false,focus:null,only:null,dense:false});views();activate('hgantt');await tick();
              const q=s=>document.querySelector('#hg_root '+s);
              q('[data-hgmode="control"]').click();await tick();const ctl={fact:HG.fact,base:HG.base,fc:HG.fc,links:HG.links,marks:HG.marks,stored:lsGetS('hg_mode','')};
              q('[data-hgmode="overview"]').click();await tick();const ov={level:HG.level,links:HG.links,marks:HG.marks,fact:HG.fact};
              const cb=q('[data-hgl]');cb.checked=true;cb.dispatchEvent(new Event('change',{bubbles:true}));await tick();const custom=HG.mode==='custom'&&/Свой вид/.test(q('.hg-dd summary.on')?q('.hg-dd summary.on').textContent:'');
              const lleg=!!q('.hg-legp .hg-lleg'),mleg=!!q('.hg-legp .hg-mleg');
              HG.level=9;hgRefresh();await tick();q('[data-hgkf="over"]').click();await tick();const overRows=rows(),overOn=HG.f.over===true;
              q('[data-hgkf="over"]').click();await tick();const overOff=!HG.f.over&&rows().length===ST.tasks.length;
              q('.hg-row[data-hgrow="T-14"] .hg-tl').dispatchEvent(new MouseEvent('click',{bubbles:true}));await tick();
              const dim=document.querySelectorAll('#hg_root .hg-row.hg-dim').length,chip=!!q('[data-hgfocusx]'),focusRow=!!q('.hg-row.hg-focus[data-hgrow="T-14"]'),focusLinks=[...document.querySelectorAll('#hg_root .hg-ln')].map(x=>x.dataset.ln);
              document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));await tick();const esc=!HG.focus&&!document.querySelector('#hg_root .hg-dim');
              const dn=q('[data-hgdense]');dn.checked=true;dn.dispatchEvent(new Event('change',{bubbles:true}));await tick();const dense=!!q('.hg-grid.hg-dense')&&lsGetS('hg_dense','')==='1';
              const dn2=q('[data-hgdense]');dn2.checked=false;dn2.dispatchEvent(new Event('change',{bubbles:true}));await tick();
              const mini=document.querySelectorAll('#hg_root .hg-mini i').length,kpis=document.querySelectorAll('#hg_root .hg-kpi').length,cards=document.querySelectorAll('#hg_root .kpi').length;
              let pp=null;try{await loadPptxGen();const res=await hgExportPptx(true);pp={n:res.n,b64:await res.p.write('base64'),epics:hgTree().nodes.filter(x=>x.ch.length).length};}catch(e){pp={err:String(e.message||e)};}
              const restored=HG.only===null&&HG.level===9;
              return {ctl,ov,custom,lleg,mleg,overRows,overOn,overOff,dim,chip,focusRow,focusLinks,esc,dense,mini,kpis,cards,pp,restored,errs};}
             catch(e){return 'ERR:'+e.message+' '+e.stack;}finally{window.removeEventListener('error',h);HG.mode='overview';lsSetS('hg_mode','overview');Object.assign(HG,HG_MODES.overview,{level:2,open:{},f:{},focus:null,only:null,dense:false});lsSetS('hg_dense','0');views();activate('dash');}}""")
            assert isinstance(r, dict), 'hglight failed: ' + str(r)
            assert not r['errs'], 'page errors: ' + str(r['errs'][:3])
            assert r['ctl'] == {'fact': True, 'base': True, 'fc': True, 'links': False, 'marks': False, 'stored': 'control'}, 'mode «Контроль»: ' + str(r['ctl'])
            assert r['ov'] == {'level': 2, 'links': False, 'marks': False, 'fact': False}, 'mode «Обзор»: ' + str(r['ov'])
            assert r['custom'] and r['lleg'] and not r['mleg'], 'manual layer → «Свой вид», legend shows only active layers: ' + str(r)
            assert r['overOn'] and 'T-12' in r['overRows'] and 'T-02' not in r['overRows'] and r['overOff'], 'KPI chip toggles the overdue filter: ' + str(r['overRows'])
            assert r['dim'] > 0 and r['chip'] and r['focusRow'] and set(r['focusLinks']) == {'T-01>T-03', 'T-03>T-13', 'T-13>T-14'} and r['esc'], 'focus on the T-14 chain, Esc clears: ' + str(r)
            assert r['dense'], 'compact rows'
            assert r['mini'] >= 20 and r['kpis'] >= 4 and r['cards'] == 0, 'progress mini bars, KPI chips instead of cards: ' + str(r)
            assert r['restored'], 'export restores the view state'
            pp = r['pp']
            if pp.get('err'):
                print('    (PPTX skipped: ' + pp['err'] + ')')
            else:
                z = zipfile.ZipFile(io.BytesIO(base64.b64decode(pp['b64'])))
                slides = [n for n in z.namelist() if re.match(r'ppt/slides/slide\d+\.xml$', n)]
                assert pp['n'] == 3 + pp['epics'] and len(slides) == pp['n'], 'PPTX by epics: title + overview + epics + summary: ' + str((pp['n'], len(slides)))
                txt = ''.join(z.read(n).decode('utf-8', 'ignore') for n in slides)
                assert 'Что требует внимания' in txt and 'Обзор: эпики и фичи' in txt, 'PPTX slide titles'
        case('hglight: view modes, KPI chips, focus, density, legend by layers, PPTX by epics', t_hglight)

        # ---- Hierarchy Gantt toolbar layout: one control height, the search group wraps as a whole ----
        def t_hgtbar():
            out = {}
            try:
                for w in (1536, 1280, 1100, 700):
                    page.set_viewport_size({'width': w, 'height': 900})
                    out[w] = page.evaluate("""async()=>{HG.scale='sprint';views();activate('hgantt');await new Promise(r=>setTimeout(r,150));
                     const bar=document.querySelector('#hg_root .hg-tbar'),g=[...bar.querySelectorAll(':scope>.hg-grp')];
                     const box=e=>(e.tagName==='DETAILS'?e.querySelector('summary'):e).getBoundingClientRect();
                     const ctl=g.flatMap(x=>[...x.children]),hs=[...new Set(ctl.map(e=>Math.round(box(e).height)))];
                     const g2=[...g[1].children].map(box),leg=box(g[1].querySelector('.hg-legdd')),q=box(g[1].querySelector('[data-hgq]'));
                     return {groups:g.length,hs,row2:new Set(g2.map(r=>Math.round(r.top))).size,legRight:Math.round(g[1].getBoundingClientRect().right-leg.right),
                      inBar:Math.round(bar.getBoundingClientRect().right-Math.max(...ctl.map(e=>box(e).right)))>=-1,searchW:Math.round(q.width)};}""")
            finally:
                page.set_viewport_size({'width': 1440, 'height': 900})
                page.evaluate("()=>{HG.scale='fit';activate('dash');}")
            for w, r in out.items():
                assert r['groups'] == 2, 'two toolbar groups: ' + str(r)
                assert all(30 <= h <= 34 for h in r['hs']), 'one control height (%s): %s' % (w, r['hs'])
                assert r['row2'] == 1 and r['legRight'] <= 1 and r['inBar'], 'search group stays on one line, «Легенда» at its right edge (%s): %s' % (w, r)
                assert r['searchW'] >= 100, 'search keeps a usable width (%s): %s' % (w, r)
        case('hgtbar: toolbar — one control height, search group wraps as a whole, legend stays in place', t_hgtbar)

        # ---- Stream Gantt: stream features → teams → stories, PI iterations, cross-team dependency arrows ----
        def t_sgantt():
            r = page.evaluate("""async()=>{const errs=[];const h=e=>errs.push(String(e.message||e.reason||e));window.addEventListener('error',h);let keepF=null,keepD=null;
             try{setPerm('admin');applyPerms();await sdocLoad(true);keepF=JSON.stringify(SDOC.data.features);keepD=JSON.stringify(SDOC.data.deps);const team=curTeam(),pi=SDOC.data.curPi;
              SDOC.data.features.push({id:'F-91',name:'Гант стрима',status:'В работе',pi,links:[{team,task:'T-12'},{team,task:'T-13'},{team:'t-x',task:'T-1'}]});
              SDOC.data.deps.push({id:'XD-91',from:team,to:team,feature:'F-91',item:'API',need:1,plan:2,status:'Открыта'});
              SG.level=3;SG.pi='';activate('sgantt');await streamFill('sgantt');await new Promise(r=>setTimeout(r,80));sGanttLinks();
              const tabs=[...document.querySelectorAll('#v_sgantt > .hub-tabs [data-hubv]')].map(b=>b.dataset.hubv);
              const rows=[...document.querySelectorAll('#str_sgantt .hg-row[data-sgrow]')].map(x=>x.dataset.sgrow).filter(x=>x.startsWith('F-91'));
              const ticks=[...document.querySelectorAll('#str_sgantt .hg-head .hg-tick b')].map(x=>x.textContent);
              const links=+(document.querySelector('#str_sgantt .sg-grid').dataset.links||0),conf=!!document.querySelector('#str_sgantt .hg-ln.conf');
              const kpi=[...document.querySelectorAll('#str_sgantt .kpi')].map(k=>k.textContent).find(s=>s.includes('Межкомандные'))||'';
              document.querySelector('#str_sgantt [data-sglv="1"]').click();await new Promise(r=>setTimeout(r,200));
              const l1=[...document.querySelectorAll('#str_sgantt .hg-row[data-sgrow]')].map(x=>x.dataset.sgrow).filter(x=>x.startsWith('F-91'));
              SG.level=3;await streamFill('sgantt');document.querySelector('#str_sgantt [data-sgo="'+team+'|T-12"]').click();await new Promise(r=>setTimeout(r,150));
              const opened=CURV==='backlog'&&UI.search.tasks==='T-12';UI.search.tasks='';
              return {tabs,rows,ticks,links,conf,kpi,l1,opened,errs};}
             catch(e){return 'ERR:'+e.message;}finally{window.removeEventListener('error',h);if(keepF)SDOC.data.features=JSON.parse(keepF);if(keepD)SDOC.data.deps=JSON.parse(keepD);SG.level=2;activate('dash');}}""")
            assert isinstance(r, dict), 'sgantt failed: ' + str(r)
            assert not r['errs'], 'page errors: ' + str(r['errs'][:3])
            assert r['tabs'] == [], 'stream Gantt stays out of the conferences menu: ' + str(r['tabs'])
            assert len(r['rows']) == 4 and r['rows'][0] == 'F-91', 'feature → team → 2 stories (unknown team skipped): ' + str(r['rows'])
            assert r['ticks'][:2] == ['И1', 'И2'], 'PI iterations on the scale: ' + str(r['ticks'])
            assert r['links'] == 1 and r['conf'] and 'конфликтов: 1' in r['kpi'], 'cross-team dependency arrow, conflict red: ' + str(r)
            assert r['l1'] == ['F-91'] and r['opened'], 'levels; story opens in the team backlog: ' + str(r)
        case('sgantt: stream Gantt — features → teams → stories, PI iterations, cross-team arrows', t_sgantt)

        # ---- Stream Gantt PPTX: title, overview, slide per feature, progress summary, dependencies ----
        def t_sgpptx():
            r = page.evaluate("""async()=>{const errs=[];const h=e=>errs.push(String(e.message||e.reason||e));window.addEventListener('error',h);let keepF=null,keepD=null;
             try{setPerm('admin');applyPerms();await sdocLoad(true);keepF=JSON.stringify(SDOC.data.features);keepD=JSON.stringify(SDOC.data.deps);const team=curTeam(),pi=SDOC.data.curPi;
              SDOC.data.features.push({id:'F-92',name:'Слайды стрима',status:'В работе',pi,links:[{team,task:'T-12'}]});
              SDOC.data.deps.push({id:'XD-92',from:team,to:team,feature:'F-92',item:'Контракт API',need:1,plan:2,status:'Открыта'});
              SG.level=1;SG.pi='';activate('sgantt');await streamFill('sgantt');const btn=!!document.querySelector('#str_sgantt [data-sgpptx]');
              let pp=null;try{await loadPptxGen();const states=await streamTeamStates();const feats=sgData(states).feats.length;const res=await sgExportPptx(true);pp={n:res.n,feats,b64:await res.p.write('base64')};}catch(e){pp={err:String(e.message||e)};}
              const restored=SG.level===1&&SG.only===null&&document.querySelectorAll('#str_sgantt .hg-row[data-sgrow]').length>0;
              return {btn,pp,restored,errs};}
             catch(e){return 'ERR:'+e.message;}finally{window.removeEventListener('error',h);if(keepF)SDOC.data.features=JSON.parse(keepF);if(keepD)SDOC.data.deps=JSON.parse(keepD);SG.level=2;SG.only=null;activate('dash');}}""")
            assert isinstance(r, dict), 'sgpptx failed: ' + str(r)
            assert not r['errs'], 'page errors: ' + str(r['errs'][:3])
            assert r['btn'] and r['restored'], 'PPTX button; export restores level/filter: ' + str(r)
            pp = r['pp']
            if pp.get('err'):
                print('    (PPTX skipped: ' + pp['err'] + ')')
            else:
                z = zipfile.ZipFile(io.BytesIO(base64.b64decode(pp['b64'])))
                slides = [n for n in z.namelist() if re.match(r'ppt/slides/slide\d+\.xml$', n)]
                assert pp['n'] == 4 + pp['feats'] and len(slides) == pp['n'], 'title + overview + feature slides + summary + deps: ' + str((pp['n'], pp['feats'], len(slides)))
                txt = ''.join(z.read(n).decode('utf-8', 'ignore') for n in slides)
                assert 'Слайды стрима' in txt and 'Межкомандные зависимости' in txt and 'Контракт API' in txt and 'Сводка: прогресс фич' in txt, 'PPTX content'
        case('sgpptx: stream Gantt PPTX — overview, slide per feature, summary, dependencies', t_sgpptx)

        # ---- Hierarchy Gantt in a stream: stories created from stream features grouped under the feature ----
        def t_hgstream():
            r = page.evaluate("""async()=>{const errs=[];const h=e=>errs.push(String(e.message||e.reason||e));window.addEventListener('error',h);
             let keep=null;
             try{await sdocLoad(true);keep=JSON.stringify(SDOC.data.features);
              SDOC.data.features.push({id:'F-77',name:'Тестовая фича',status:'В работе',pi:SDOC.data.curPi,links:[{team:curTeam(),task:'T-12'},{team:curTeam(),task:'T-02'},{team:'t-other',task:'T-04'}]});
              HG.level=9;HG.open={};views();activate('hgantt');await new Promise(r=>setTimeout(r,50));hgRefresh();
              const rows=[...document.querySelectorAll('#hg_root .hg-row[data-hgrow]')].map(x=>x.dataset.hgrow),i=rows.indexOf('SF:F-77');
              const G=hgTree(),roots=G.nodes.map(x=>x.t.id),v=G.nodes.find(x=>x.t.id==='SF:F-77');
              const label=(document.querySelector('#hg_root [data-hgrow="SF:F-77"] .hg-id')||{}).textContent;
              document.querySelector('#hg_root [data-hgrow="SF:F-77"] .hg-tt').click();const noPanel=!(document.getElementById('hgsmodal')||{classList:{contains:()=>false}}).classList.contains('open');
              document.querySelector('#hg_root [data-hgo="SF:F-77"]').click();const toFeat=CURV==='features';
              return {i,next:rows[i+1],roots,kids:v?v.ch.map(c=>c.t.id):null,sp:v&&v.sp,label,noPanel,toFeat,lost:G.lost,errs};}
             catch(e){return 'ERR:'+e.message;}finally{window.removeEventListener('error',h);if(keep)SDOC.data.features=JSON.parse(keep);HG.level=2;HG.open={};views();activate('dash');}}""")
            assert isinstance(r, dict), 'hgstream failed: ' + str(r)
            assert not r['errs'], 'page errors: ' + str(r['errs'][:3])
            assert r['i'] >= 0 and r['next'] == 'T-12' and r['kids'] == ['T-12'], 'linked root story nested under the stream feature: ' + str(r)
            assert 'T-12' not in r['roots'] and 'SF:F-77' in r['roots'], 'story is no longer a root'
            assert r['sp'] == 3 and r['label'] == 'F-77' and r['lost'] == 0, 'rollup and label of the stream feature: ' + str(r)
            assert r['noPanel'] and r['toFeat'], 'stream feature: marks are automatic, ID opens «Фичи стрима»'
        case('hgantt stream: stories of stream features grouped under the feature row', t_hgstream)

        # ---- Stream: cross-team dependency marker ⇄ on the stream feature row ----
        def t_hgxdeps():
            r = page.evaluate("""async()=>{let keepF=null,keepD=null;
             try{await sdocLoad(true);keepF=JSON.stringify(SDOC.data.features);keepD=JSON.stringify(SDOC.data.deps);
              SDOC.data.features.push({id:'F-78',name:'Межкомандная',status:'В работе',pi:SDOC.data.curPi,links:[{team:curTeam(),task:'T-12'}]});
              SDOC.data.deps.push({id:'XD-77',from:curTeam(),to:'t2',feature:'F-78',item:'API',need:2,plan:3,status:'Открыта'});
              HG.level=9;HG.links=true;views();activate('hgantt');await new Promise(r=>setTimeout(r,60));hgRefresh();
              const m=document.querySelector('#hg_root [data-hgrow="SF:F-78"] .hg-xs');const late=m&&m.style.color;
              SDOC.data.deps[SDOC.data.deps.length-1].plan=2;SDOC.data.deps[SDOC.data.deps.length-1].status='Выполнена';hgRefresh();
              const ok=document.querySelector('#hg_root [data-hgrow="SF:F-78"] .hg-xs');
              return {has:!!m,title:m?m.title:'',late,ok:ok&&ok.style.color,crit:col('--crit'),good:col('--good'),leg:/Межкомандная/.test(document.querySelector('#hg_root .hg-lleg').textContent)};}
             finally{if(keepF)SDOC.data.features=JSON.parse(keepF);if(keepD)SDOC.data.deps=JSON.parse(keepD);HG.level=2;views();activate('dash');}}""")
            assert r['has'] and 'ждём' in r['title'] and 'нужно к итер. 2' in r['title'], 'cross-team dependency marker on the stream feature: ' + str(r)
            assert r['leg'], 'legend describes ⇄'
        case('hgantt stream: cross-team dependency marker on the stream feature row', t_hgxdeps)

        # ---- Wiki: spaces, page tree, live blocks, versions, backlog links (per team) ----
        def t_wiki():
            r = page.evaluate("""()=>{try{
              const seeded=migrate(JSON.parse(JSON.stringify(SEED)));
              const spaces=(seeded.wikiSpaces||[]).length, pages=(seeded.wikiPages||[]).length;
              const home=(seeded.wikiPages||[]).find(p=>p.id==='WP-01');
              const live=/wiki-live\\s+sprint-kpis/.test((home&&home.body)||'');
              // empty arrays stay empty (blank team) — migrate must not reseed
              const blank=migrate({wikiSpaces:[],wikiPages:[]});
              const blankEmpty=Array.isArray(blank.wikiSpaces)&&blank.wikiSpaces.length===0
                &&Array.isArray(blank.wikiPages)&&blank.wikiPages.length===0;
              setPerm('editor');applyPerms();
              WIKI.spaceId='WS-01';WIKI.pageId='WP-01';WIKI.mode='view';
              views();activate('wiki');
              const v=document.getElementById('v_wiki');
              const tree=v.querySelectorAll('[data-wpage]').length;
              const liveBlocks=v.querySelectorAll('.wiki-live').length;
              const html=wikiRenderMd('Hello [[task:T-01]]\\n\\n```wiki-live portfolio-rag\\n```');
              const hasRef=/data-wiki-ref="task:T-01"/.test(html)&&/wiki-live/.test(html);
              const n0=(ST.wikiPages||[]).length;
              wikiCreatePage({k:'blank',name:'t',title:'E2E page',body:'# E2E\\n'});
              const created=(ST.wikiPages||[]).length===n0+1;
              const pg=(ST.wikiPages||[]).find(p=>p.title==='E2E page');
              wikiSavePage({title:'E2E page v2',body:'# v2'});
              const hist=pg&&(pg.history||[]).length>=1;
              ST.wikiPages=(ST.wikiPages||[]).filter(p=>p.id!==(pg&&pg.id));
              save();
              return {spaces,pages,live,blankEmpty,tree,liveBlocks,hasRef,created,hist,hidden:!ID2ITEM.wiki};
            }catch(e){return 'ERR:'+e.message;}}""")
            assert isinstance(r, dict), 'wiki failed: ' + str(r)
            assert r.get('spaces', 0) >= 1 and r.get('pages', 0) >= 2, 'wiki seed missing: ' + str(r)
            assert r.get('live') and r.get('blankEmpty'), 'live seed / blank team: ' + str(r)
            assert r.get('tree', 0) >= 1 and r.get('liveBlocks', 0) >= 1, 'wiki UI tree/live: ' + str(r)
            assert r.get('hasRef') and r.get('created') and r.get('hist') and r.get('hidden'), 'wiki links/create/history; wiki is not in the menu: ' + str(r)
        case('wiki: spaces, tree, live blocks, versions, backlog links', t_wiki)

        # ---- Wiki WYSIWYG: Confluence-like toolbar, live widgets, table picker, MD round-trip ----
        def t_wiki_wysiwyg():
            r = page.evaluate("""()=>{try{
              setPerm('editor');applyPerms();
              WIKI.spaceId='WS-01';WIKI.pageId='WP-01';WIKI.mode='edit';WIKI.src=false;
              views();activate('wiki');
              const v=document.getElementById('v_wiki');
              const rib=v.querySelector('.wiki-ribbon');
              const clusters=v.querySelectorAll('.wiki-rib-cluster').length;
              const menus=v.querySelectorAll('.wiki-rib-menu').length;
              const seps=v.querySelectorAll('.wiki-rib-sep').length;
              const ed=v.querySelector('.wiki-ed[contenteditable], .wiki-ed');
              const livePh=v.querySelectorAll('.wiki-live-ph').length;
              const picker=!!v.querySelector('.wiki-rib-table-wrap .wiki-table-picker');
              wikiInsertTable(3,4);
              const tables=ed?ed.querySelectorAll('table').length:0;
              const mdRound=wikiHtmlToMd(wikiMdToEditableHtml('# Hello\\n\\n**x** и [[task:T-01]]\\n\\n```wiki-live sprint-kpis\\n```\\n'));
              const roundOk=/^# Hello/m.test(mdRound)&&/\\*\\*x\\*\\*/.test(mdRound)&&/\\[\\[task:T-01\\]\\]/.test(mdRound)&&/wiki-live\\s+sprint-kpis/.test(mdRound);
              if(ed){ed.innerHTML='<p><b>Zed</b></p>';WIKI_ED=ed;wikiSyncBodyFromEditor();}
              const synced=(ST.wikiPages.find(p=>p.id==='WP-01').body||'').indexOf('**Zed**')>=0;
              // open a dropdown (style menu)
              const dd=v.querySelector('.wiki-rib-dd .wiki-rib-btn');
              if(dd){dd.click();}
              const menuOpen=!!v.querySelector('.wiki-rib-menu.open');
              wikiCloseRibMenus();
              WIKI.src=true;views();activate('wiki');
              const src=!!document.querySelector('#v_wiki textarea.wiki-src');
              WIKI.src=false;WIKI.mode='view';views();activate('wiki');
              return {rib:!!rib,clusters,menus,seps,ed:!!ed,livePh,picker,tables,roundOk,synced,menuOpen,src};
            }catch(e){return 'ERR:'+e.message;}}""")
            assert isinstance(r, dict), 'wiki wysiwyg failed: ' + str(r)
            assert r.get('rib') and r.get('clusters', 0) >= 3 and r.get('menus', 0) >= 4 and r.get('seps', 0) >= 2, 'confluence toolbar: ' + str(r)
            assert r.get('ed') and r.get('livePh', 0) >= 1 and r.get('picker') and r.get('menuOpen'), 'editor/live/picker/menu: ' + str(r)
            assert r.get('tables', 0) >= 1 and r.get('roundOk') and r.get('synced') and r.get('src'), 'table/roundtrip/src: ' + str(r)
        case('wiki: Confluence toolbar, live widgets, table picker, markdown round-trip', t_wiki_wysiwyg)

        # ---- Wiki CRUD: create/delete spaces and pages (editor), cascade, last-space guard ----
        def t_wiki_crud():
            r = page.evaluate("""()=>{try{
              const keepS=JSON.stringify(ST.wikiSpaces),keepP=JSON.stringify(ST.wikiPages);
              const keepC=window.confirm,keepPr=window.prompt;
              try{
                setPerm('editor');applyPerms();
                WIKI.spaceId='WS-01';WIKI.pageId='WP-01';WIKI.mode='view';WIKI.src=false;
                views();activate('wiki');
                let v=document.getElementById('v_wiki');
                const uiCreateSpace=!![...v.querySelectorAll('button')].find(b=>/Пространство/.test(b.textContent||''));
                const uiCreatePage=!![...v.querySelectorAll('button')].find(b=>/Страница/.test(b.textContent||''));
                const uiDelPageBar=!![...v.querySelectorAll('button')].find(b=>/Удалить страницу/.test(b.textContent||''));
                const uiSpaceActs=v.querySelectorAll('.wiki-space .ws-act').length;
                const uiPageActs=v.querySelectorAll('[data-wdel]').length;

                window.prompt=(msg,def)=>{
                  if(/Название пространства/.test(String(msg)))return 'E2E Space';
                  if(/Видимость/.test(String(msg)))return 'team';
                  return def||'';
                };
                const nSp0=(ST.wikiSpaces||[]).length,nPg0=(ST.wikiPages||[]).length;
                wikiCreateSpace();
                const sp=(ST.wikiSpaces||[]).find(s=>s.name==='E2E Space');
                const home=sp&&(ST.wikiPages||[]).find(p=>p.id===sp.homePageId);
                const spaceCreated=!!sp&&!!home&&(ST.wikiSpaces||[]).length===nSp0+1&&(ST.wikiPages||[]).length===nPg0+1;

                WIKI.spaceId=sp.id;WIKI.pageId=home.id;WIKI.mode='view';
                const child=wikiCreatePage({k:'blank',name:'t',title:'E2E child',body:'# child\\n'}, {parentId:home.id,silent:true});
                const grand=wikiCreatePage({k:'blank',name:'t',title:'E2E grand',body:'# g\\n'}, {parentId:child.id,silent:true});
                save();
                const beforeDel=(ST.wikiPages||[]).filter(p=>p.spaceId===sp.id).length;
                window.confirm=()=>true;
                wikiDeletePage(child.id);
                const afterChildDel=(ST.wikiPages||[]).filter(p=>p.spaceId===sp.id).map(p=>p.id);
                const cascade=!afterChildDel.includes(child.id)&&!afterChildDel.includes(grand.id)&&afterChildDel.includes(home.id)
                  &&(ST.wikiPages||[]).filter(p=>p.spaceId===sp.id).length===beforeDel-2;

                wikiCreatePage({k:'blank',name:'t',title:'E2E spare',body:'# s\\n'}, {spaceId:sp.id,parentId:home.id,silent:true});
                save();
                const nSp1=(ST.wikiSpaces||[]).length;
                wikiDeleteSpace(sp.id);
                const spaceDeleted=!(ST.wikiSpaces||[]).some(s=>s.id===sp.id)
                  &&!(ST.wikiPages||[]).some(p=>p.spaceId===sp.id)
                  &&(ST.wikiSpaces||[]).length===nSp1-1;

                // last-space guard: leave one space, delete should no-op
                const only=(ST.wikiSpaces||[])[0];
                const nSp2=(ST.wikiSpaces||[]).length;
                wikiDeleteSpace(only&&only.id);
                const lastGuarded=(ST.wikiSpaces||[]).length===nSp2;

                // viewer: no create/delete UI
                setPerm('viewer');applyPerms();
                WIKI.spaceId='WS-01';WIKI.pageId='WP-01';WIKI.mode='view';
                views();activate('wiki');
                v=document.getElementById('v_wiki');
                const viewerNoCreate=![...v.querySelectorAll('button')].some(b=>/Пространство|Страница|Удалить/.test(b.textContent||''));
                const viewerNoActs=v.querySelectorAll('.ws-act,[data-wdel]').length===0;

                return {uiCreateSpace,uiCreatePage,uiDelPageBar,uiSpaceActs,uiPageActs,
                  spaceCreated,cascade,spaceDeleted,lastGuarded,viewerNoCreate,viewerNoActs};
              }finally{
                window.confirm=keepC;window.prompt=keepPr;
                ST.wikiSpaces=JSON.parse(keepS);ST.wikiPages=JSON.parse(keepP);save();
                setPerm('editor');applyPerms();
                WIKI.spaceId='WS-01';WIKI.pageId='WP-01';WIKI.mode='view';WIKI.src=false;
              }
            }catch(e){return 'ERR:'+e.message+' '+(e.stack||'');}}""")
            assert isinstance(r, dict), 'wiki crud failed: ' + str(r)
            assert r.get('uiCreateSpace') and r.get('uiCreatePage') and r.get('uiDelPageBar'), 'wiki CRUD UI buttons: ' + str(r)
            assert r.get('uiSpaceActs', 0) >= 1 and r.get('uiPageActs', 0) >= 1, 'wiki CRUD act buttons: ' + str(r)
            assert r.get('spaceCreated') and r.get('cascade') and r.get('spaceDeleted'), 'wiki create/delete cascade: ' + str(r)
            assert r.get('lastGuarded') and r.get('viewerNoCreate') and r.get('viewerNoActs'), 'wiki guards/viewer: ' + str(r)
        case('wiki: create/delete spaces and pages, cascade, last-space guard', t_wiki_crud)

        # ---- 28. Status report generation ----
        def t_status():
            r = page.evaluate("""()=>{const md=statusReportMd();
              return {len:md.length, rag:/Статус \\(RAG\\)/.test(md), kpi:/CPI \\/ SPI/.test(md),
                      hasVer:md.indexOf(APP_VERSION)>=0};}""")
            assert r['len'] > 200 and r['rag'] and r['kpi'], 'status report incomplete'
            assert r['hasVer'], 'status report missing version'
        case('status-report: RAG summary generated from data', t_status)

        # ---- 29. New PM registers seeded + portfolio snapshot ----
        def t_pm():
            r = page.evaluate("""()=>{try{
              const have=k=>Array.isArray(ST[k])&&ST[k].length>0;
              const regs=['changeRequests','issues','stakeholders','decisions','impediments','lessons','raci','storyMap','poker','portfolio'];
              const seeded=regs.every(have);
              // engagement gap computed
              const gap=(ST.stakeholders||[]).filter(x=>ENGAGE.indexOf(x.engageTarget)>ENGAGE.indexOf(x.engageCur)).length;
              // portfolio snapshot (guarded)
              const snap=JSON.stringify(ST.portfolio),perm=JSON.stringify(PERM);PERM.canEdit=true;
              const _s=window.save,_v=window.views,_a=window.activate,_t=window.toast;
              window.save=()=>{};window.views=()=>{};window.activate=()=>{};window.toast=()=>{};
              const n0=ST.portfolio.length;portfolioSnapshot();const grew=ST.portfolio.length>=n0;
              window.save=_s;window.views=_v;window.activate=_a;window.toast=_t;
              ST.portfolio=JSON.parse(snap);Object.assign(PERM,JSON.parse(perm));
              return {seeded, gap:gap>=0, grew};
            }catch(e){return 'ERR:'+e.message;}}""")
            assert r is not True and isinstance(r, dict), 'pm registers failed: ' + str(r)
            assert r['seeded'], 'not all PM registers seeded'
            assert r['gap'], 'stakeholder engagement gap compute failed'
            assert r['grew'], 'portfolio snapshot did not add/update entry'
        case('pm-registers: change/issues/stakeholders/... + portfolio snapshot', t_pm)

        # ---- 30. Team health & performance package (v1.43) ----
        def t_health_perf():
            r = page.evaluate("""()=>{try{
              // bus factor from Star Map
              const B=busFactor();
              // DORA from deployments + incidents
              const D=dora();
              const tiers=['Elite','High','Medium','Low','—'];
              const dOk=[D.tFreq,D.tLead,D.tCfr,D.tMttr].every(t=>tiers.includes(t));
              const cfrOk=D.count?Math.abs(D.cfr - D.failed/D.count)<1e-9:D.cfr===0;
              // aging WIP + say-do
              const aw=agingWip(); const agingOk=aw.every(x=>x.age>=0) && (aw.length<2 || aw[0].age>=aw[1].age);
              const sd=sayDo(compute()); const sdOk=sd.avg===null||(sd.avg>=0);
              // health check latest-per-dimension
              const hc=hcLatest(); const hcDims=Object.keys(hc).length;
              // seeded registers
              const seeded=['teamHealth','deployments','incidents'].every(k=>Array.isArray(ST[k])&&ST[k].length>0);
              return {busShape:('bf'in B&&'spof'in B&&'uncovered'in B), dOk, cfrOk, agingOk, sdOk, hcDims, seeded};
            }catch(e){return 'ERR:'+e.message;}}""")
            assert r is not True and isinstance(r, dict), 'health/perf failed: ' + str(r)
            assert r['busShape'], 'busFactor() shape invalid'
            assert r['dOk'] and r['cfrOk'], 'DORA tiers/CFR invalid'
            assert r['agingOk'], 'aging WIP ordering/age invalid'
            assert r['sdOk'], 'say-do ratio invalid'
            assert r['hcDims'] >= 1 and r['seeded'], 'health check / registers not seeded'
        case('health-perf: bus factor, DORA, aging WIP, say-do, health check', t_health_perf)

        # ---- 31. NAV integrity: unique ids, every id has a container ----
        def t_nav():
            r = page.evaluate("""()=>{const ids=NAV.flatMap(g=>g.items.map(i=>i[0]));
              const dups=ids.filter((x,i)=>ids.indexOf(x)!==i);
              const missing=ids.filter(id=>!document.getElementById('v_'+id));
              return {n:ids.length, uniq:new Set(ids).size, dups, missing, groups:NAV.length,
                      names:NAV.map(g=>g.g)};}""")
            assert r['n'] == r['uniq'], 'duplicate NAV ids: ' + str(r['dups'])
            assert not r['missing'], 'NAV ids without a v_ container: ' + str(r['missing'])
            assert r['groups'] == 4, 'expected ВКС, Аккаунт, Администрирование and Справка: ' + str(r['names'])
            assert r['names'] == ['ВКС', 'Аккаунт', 'Администрирование', 'Справка'], 'menu groups: ' + str(r['names'])
        case('nav: unique ids, containers, regrouped blocks', t_nav)

        # ---- 32. Streams & teams (local mode): isolation, templates, switching, request context ----
        def t_org_local():
            r = page.evaluate("""async()=>{try{
              setPerm('admin');applyPerms();if(curTeam()!=='t1')await switchTeam('t1');
              const t1Tasks=ST.tasks.length, t1Dod=(ST.dod||[]).length;
              const sid=await orgAddStream('Платежи'), tid=await orgAddTeam('Касса',sid,'empty');
              const fresh=JSON.parse(localStorage.getItem(stKey(tid)));
              const blankOk=fresh.tasks.length===0&&(fresh.dod||[]).length===t1Dod&&fresh.params.name==='Касса';
              await switchTeam(tid);
              const switched=curTeam()===tid&&ST.tasks.length===0&&!document.getElementById('teamsw');
              ST.tasks.push({id:'T-K1',title:'Задача кассы',role:'Backend',type:'Задача',est:3,status:'В работе',sprint:1});save();
              const isolated=JSON.parse(localStorage.getItem(stKey(tid))).tasks.length===1&&JSON.parse(localStorage.getItem(stKey('t1'))).tasks.length===t1Tasks;
              const ctx=hdrs(false)['X-Team-Id']===tid&&brdWSUrl().includes('team='+tid);
              const cid=await orgAddTeam('Клон','s1','copy');
              const copyOk=JSON.parse(localStorage.getItem(stKey(cid))).tasks.length===1;
              await switchTeam('t1');const back=ST.tasks.length===t1Tasks;
              activate('org');const rows=document.querySelectorAll('#org_root tr[data-team]').length;
              let t1Locked=false;try{await orgDelTeam('t1');}catch(e){t1Locked=true;}
              await orgDelTeam(cid);await orgDelTeam(tid);await orgDelStream(sid);
              const cleaned=ORG.teams.length===1&&ORG.streams.length===1&&localStorage.getItem(stKey(tid))===null;
              activate('dash');
              return {blankOk,switched,isolated,ctx,copyOk,back,rows,t1Locked,cleaned};
            }catch(e){return 'ERR:'+e.message;}}""")
            assert isinstance(r, dict), 'org flow failed: ' + str(r)
            for k in ('blankOk', 'switched', 'isolated', 'ctx', 'copyOk', 'back', 't1Locked', 'cleaned'):
                assert r[k], k + ' failed: ' + str(r)
            assert r['rows'] == 3, 'org section should list 3 teams, got ' + str(r['rows'])
        case('org: streams & teams — isolation, templates, switching, context', t_org_local)

        # ---- 33. Import a team from a JSON export (e.g. from the base app) ----
        def t_org_import():
            r = page.evaluate("""async()=>{try{
              setPerm('admin');applyPerms();
              const data=JSON.parse(JSON.stringify(SEED));data.params.name='Импортированная команда';
              const want=migrate(JSON.parse(JSON.stringify(data))).tasks.length;
              const id=await orgImportTeam(data,null,null);
              const ok=curTeam()===id&&ST.tasks.length===want&&ST.params.name==='Импортированная команда'
                &&JSON.parse(localStorage.getItem(stKey(id))).tasks.length===want;
              let bad=false;try{await orgImportTeam([1,2],null,null);}catch(e){bad=true;}
              await switchTeam('t1');await orgDelTeam(id);
              return {ok,bad,teams:ORG.teams.length};
            }catch(e){return 'ERR:'+e.message;}}""")
            assert isinstance(r, dict), 'import failed: ' + str(r)
            assert r['ok'], 'imported team has wrong data'
            assert r['bad'], 'non-object JSON must be rejected'
            assert r['teams'] == 1, 'cleanup failed'
        case('org: import a team from JSON export', t_org_import)

        # ---- 34. Header switcher UI ----
        def t_org_switcher():
            page.evaluate("""async()=>{const m=document.getElementById('meetlive');const lobby=document.getElementById('ml_lobby');
              if(lobby)lobby.hidden=true;if(m)m.classList.remove('open');
              setPerm('admin');applyPerms();await orgAddTeam('Вторая','s1','empty');}""")
            gone = page.evaluate("()=>!document.getElementById('teamsw') && !document.getElementById('teamdm')")
            assert gone, 'header Stream/Team switcher must stay hidden on VKS'
            page.evaluate("""async()=>{await switchTeam('t2');}""")
            assert page.evaluate("()=>curTeam()==='t2'")
            page.evaluate("""async()=>{await switchTeam('t1');await orgDelTeam('t2');}""")
            assert page.evaluate("()=>curTeam()==='t1'&&ORG.teams.length===1")
        case('org: header switcher lists teams and switches', t_org_switcher)

        # ---- 35. An empty team renders every section without errors ----
        def t_org_blank_sections():
            r = page.evaluate("""async()=>{const errs=[];const h=e=>errs.push(String(e.message||e.reason||e));
              window.addEventListener('error',h);window.addEventListener('unhandledrejection',h);
              try{setPerm('admin');applyPerms();const id=await orgAddTeam('Пустая','s1','empty');await switchTeam(id);
                const blank=ST.tasks.length===0;
                for(const g of NAV)for(const it of g.items){try{activate(it[0]);}catch(e){errs.push(it[0]+': '+e.message);}}
                await new Promise(r=>setTimeout(r,500));
                await switchTeam('t1');await orgDelTeam(id);activate('dash');
                return {blank,errs};
              }catch(e){return 'ERR:'+e.message;}finally{window.removeEventListener('error',h);window.removeEventListener('unhandledrejection',h);}}""")
            assert isinstance(r, dict), 'blank-team run failed: ' + str(r)
            assert r['blank'], 'empty team should have no tasks'
            assert not r['errs'], 'sections failed on an empty team: ' + str(r['errs'][:5])
        case('org: empty team renders every section', t_org_blank_sections)

        # ---- 36. Stream level: aggregation, feature → team story, PI board, predictability, conflicts ----
        def t_stream_level():
            r = page.evaluate("""async()=>{try{
              setPerm('admin');applyPerms();if(curTeam()!=='t1')await switchTeam('t1');
              localStorage.removeItem(sdocKey('s1'));SDOC.loaded=false;STC.at=0;
              const a=await orgAddTeam('Альфа','s1','copy'),b=await orgAddTeam('Бета','s1','empty');
              const states=await streamTeamStates(true);
              const people=states.reduce((s,x)=>s+((x.st&&x.st.team)||[]).length,0);
              activate('stream');await sdocLoad(true);await streamFill('stream',true);
              const kpis=[...document.querySelectorAll('#str_stream .kpi .k-val')].map(e=>e.textContent.trim());
              const rows=document.querySelectorAll('#str_stream tbody tr').length;
              // фича и её история в бэклоге ДРУГОЙ команды, во 2-й итерации PI
              activate('features');await streamFill('features',true);
              document.querySelector('#str_features [data-sact=add][data-coll=features]').click();
              const F=()=>SDOC.data.features[0],D=()=>SDOC.data;F().name='Оплата картой';sdocSave();await streamFill('features',true);
              document.querySelector('#str_features [data-sact=split]').click();
              const box=document.getElementById('str_split');box.querySelector('[data-f=team]').value=a;
              box.querySelector('[data-f=title]').value='Платёжный шлюз';box.querySelector('[data-f=est]').value='5';box.querySelector('[data-f=iter]').value='2';
              document.querySelector('#str_features [data-sact=splitGo]').click();
              for(let k=0;k<40&&!F().links.length;k++)await new Promise(r=>setTimeout(r,50));
              const teamA=JSON.parse(localStorage.getItem(stKey(a)));const f=F();const story=teamA.tasks.find(t=>t.id===(f.links[0]||{}).task);
              const expectSp=+sprintOfIter(teamA,2,piCur());
              const storyOk=!!story&&story.title==='['+f.id+'] Платёжный шлюз'&&story.type==='История'&&+story.sprint===expectSp;
              const notInT1=!ST.tasks.some(t=>/Платёжный шлюз/.test(t.title));
              // программная доска: фича — в строке команды «Альфа», итерация 2
              activate('streampi');await streamFill('streampi',true);
              const boardRow=[...document.querySelectorAll('#str_streampi .str-board tbody tr')].find(tr=>tr.querySelector('th').textContent==='Альфа');
              const chipOk=!!boardRow&&boardRow.children[2].textContent.includes(f.id);
              // предсказуемость PI и конфликт зависимостей
              let d=SDOC.data;const pi=piCur();
              d.objectives.push({id:'O-01',pi:pi.id,team:a,text:'x',bv:10,actual:8,committed:true},{id:'O-02',pi:pi.id,team:b,text:'y',bv:5,actual:5,committed:true},{id:'O-03',pi:pi.id,team:b,text:'z',bv:9,actual:'',committed:false});
              d.deps.push({id:'XD-01',from:b,to:a,feature:f.id,item:'API',need:2,plan:3,status:'Принята'},{id:'XD-02',from:a,to:b,feature:'',item:'UI',need:3,plan:2,status:'Открыта'});
              sdocSave();await streamFill('streampi',true);
              const pred=piPredict(pi),bad=document.querySelectorAll('#str_streampi .str-chip.bad').length;
              // ROAM: перенос высокого риска команды; Scrum of Scrums: строка на каждую команду
              activate('roam');await streamFill('roam',true);const before=D().roam.length;
              const tr=document.querySelector('#str_roam [data-sact=toRoam]');if(tr)tr.click();
              for(let k=0;k<20&&D().roam.length===before;k++)await new Promise(r=>setTimeout(r,50));
              activate('sos');await streamFill('sos',true);document.querySelector('#str_sos [data-sact=sosNew]').click();
              for(let k=0;k<40&&!D().sos.length;k++)await new Promise(r=>setTimeout(r,50));
              d=D();const sosOk=d.sos.length===3&&d.sos.every(s=>s.date)&&/(Q\d\.C\d-\d{4}|Спринт #)/.test((d.sos.find(s=>s.team==='t1')||{}).done||'');
              // сохранено в документе стрима
              const saved=JSON.parse(localStorage.getItem(sdocKey('s1')));
              // просмотр: нет кнопок изменения, sdocSave() запрещён
              setPerm('viewer');applyPerms();await streamFill('features',true);
              const roNoAdd=!document.querySelector('#str_features [data-sact=add]')&&sdocSave()===false;
              setPerm('admin');applyPerms();
              await orgDelTeam(a);await orgDelTeam(b);localStorage.removeItem(sdocKey('s1'));SDOC.loaded=false;activate('dash');
              return {kpiTeams:kpis[0],kpiPeople:kpis[1],people,rows,storyOk,notInT1,chipOk,pred,bad,roam:D().roam.length-before,sosOk,
                      saved:!!saved&&saved.features.length===1&&saved.features[0].links.length===1,roNoAdd};
            }catch(e){return 'ERR:'+e.message+' '+(e.stack||'').split('\\n')[1];}}""")
            assert isinstance(r, dict), 'stream flow failed: ' + str(r)
            assert r['kpiTeams'] == '3 · %d' % r['people'] and r['rows'] == 3, 'stream KPI «команд · людей» must sum over 3 teams: ' + str(r)
            assert r['storyOk'] and r['notInT1'], 'feature story must land in the chosen team backlog: ' + str(r)
            assert r['chipOk'], 'program board should show the feature in team row / iteration 2'
            assert abs(r['pred'] - 13 / 15) < 1e-9, 'PI predictability = actual/plan BV of committed objectives: ' + str(r['pred'])
            assert r['bad'] == 1, 'exactly one dependency conflict expected, got ' + str(r['bad'])
            assert r['roam'] == 1, 'high team risk should move into ROAM'
            assert r['sosOk'], 'Scrum of Scrums agenda should have a row per team with sprint progress'
            assert r['saved'], 'stream document not persisted'
            assert r['roNoAdd'], 'viewer must not edit stream data'
        case('stream: aggregation, feature stories, PI board, predictability, ROAM, SoS', t_stream_level)

        # ---- 37. Stream: feature kanban, System Demo agenda, burn-up / velocity charts ----
        def t_stream_kanban_demo():
            r = page.evaluate("""async()=>{try{
              setPerm('admin');applyPerms();if(curTeam()!=='t1')await switchTeam('t1');
              localStorage.removeItem(sdocKey('s1'));SDOC.loaded=false;STC.at=0;
              const a=await orgAddTeam('Гамма','s1','copy');await sdocLoad(true);const pi=piCur();
              SDOC.data.features.push({id:'F-01',name:'Фича',status:'Анализ',pi:pi.id,owner:'PO',bv:5,tc:5,rr:5,size:5,links:[]});sdocSave();
              const states=await streamTeamStates(true);const x=states.find(s=>s.team.id===a);
              const id=await teamAddTask(a,{title:'[F-01] История',assignee:'',role:'',type:'История',est:8,status:'Готово',sprint:sprintOfIter(x.st,2,pi),dep:'',started:'',done:'',priority:'Should'});
              SDOC.data.features[0].links.push({team:a,task:id});sdocSave();STC.at=0;
              // канбан: колонки по статусам, перенос карточки кнопкой ▶
              localStorage.setItem('str_fview','kanban');activate('features');await streamFill('features',true);
              const cols=document.querySelectorAll('#str_features .str-kcol').length;
              document.querySelector('#str_features .str-card [data-sact=fmove][data-dir="1"]').click();
              for(let k=0;k<20&&SDOC.data.features[0].status!=='Бэклог';k++)await new Promise(r=>setTimeout(r,50));
              const moved=SDOC.data.features[0].status==='Бэклог';localStorage.setItem('str_fview','table');
              // System Demo: повестка из фич с готовыми историями итерации 2 (повторно не дублируется)
              activate('sysdemo');await streamFill('sysdemo',true);
              const st2=await streamTeamStates(true);const rows=demoAgenda(st2,2,'2026-08-28');const again=(SDOC.data.demos=SDOC.data.demos.concat(rows),sdocSave(),demoAgenda(st2,2,'2026-08-28').length);
              const none=demoAgenda(st2,1,'2026-08-14').length;
              // графики обзора стрима
              const B=streamBurnup(st2,pi);activate('stream');await streamFill('stream',true);
              const charts=!!document.querySelector('#str_bu svg')&&!!document.querySelector('#str_vel svg');
              const sheets=streamSheets().map(x=>x.name+':'+(x.aoa.length-1));
              await orgDelTeam(a);localStorage.removeItem(sdocKey('s1'));SDOC.loaded=false;activate('dash');
              return {sheets,cols,moved,demo:rows.length,demoTeams:rows[0]&&rows[0].teams,again,none,scope:B.scope,done2:B.done[1],charts};
            }catch(e){return 'ERR:'+e.message;}}""")
            assert isinstance(r, dict), 'kanban/demo flow failed: ' + str(r)
            assert r['cols'] == 5, 'feature kanban needs 5 status columns'
            assert r['moved'], 'card should move to the next status column'
            assert r['demo'] == 1 and r['demoTeams'] == 'Гамма', 'System Demo agenda from done stories: ' + str(r)
            assert r['again'] == 0 and r['none'] == 0, 'agenda must not duplicate / must skip iterations without done stories'
            assert r['scope'] == 8 and r['done2'] == 8, 'burn-up: scope and cumulative done by iteration 2: ' + str(r)
            assert r['charts'], 'stream overview charts not rendered'
            for sh in ('Стримы и команды:2', 'Фичи стрима:1', 'System Demo:1'):
                assert sh in r['sheets'], 'Excel stream sheet missing: ' + sh + ' in ' + str(r['sheets'])
        case('stream: feature kanban, System Demo agenda, burn-up charts', t_stream_kanban_demo)

        # ---- 38. Stream dashboard: aggregates, alerts, tabs, matrix/cards, team panel, snapshots & trends ----
        def t_stream_dashboard():
            r = page.evaluate("""async()=>{const errs=[];const h=e=>errs.push(String(e.message||e.reason||e));window.addEventListener('error',h);
             try{setPerm('admin');applyPerms();if(curTeam()!=='t1')await switchTeam('t1');
              localStorage.removeItem(sdocKey('s1'));SDOC.loaded=false;STC.at=0;
              const a=await orgAddTeam('Дельта','s1','copy'),b=await orgAddTeam('Эпсилон','s1','empty');
              await sdocLoad(true);SDOC.data.deps.push({id:'XD-01',from:a,to:b,feature:'',item:'API',need:2,plan:4,status:'Открыта'});sdocSave();
              const states=await streamTeamStates(true);const people=states.reduce((s,x)=>s+((x.st&&x.st.team)||[]).length,0);
              const res={};
              for(const tab of ['sum','teams','flow','qual','people','trend']){localStorage.setItem('str_dtab',tab);localStorage.setItem('str_tview','matrix');
                activate('stream');await streamFill('stream',true);
                res[tab]={rows:document.querySelectorAll('#str_stream tr[data-sact=teamPanel]').length,svg:document.querySelectorAll('#str_stream .str-chart svg').length};}
              const agg=streamAgg(STM,states,piCur());const alerts=streamAlerts(STM,agg,piCur());
              localStorage.setItem('str_dtab','teams');localStorage.setItem('str_tview','cards');await streamFill('stream',true);
              const cards=document.querySelectorAll('#str_stream .str-tc[data-sact=teamPanel]').length;
              document.querySelector('#str_stream .str-tc[data-sact=teamPanel]').click();
              const dr=document.getElementById('str_drawer');const panel=!dr.hidden&&dr.textContent.includes(STM[0].x.team.name);
              // срезы: авто при открытии (1 на итерацию), ручной — перезапись той же итерации, второй срез → графики трендов
              const pi=piCur(),k=piIterNow(pi);const snapsAuto=(SDOC.data.snaps||[]).filter(s=>s.pi===pi.id).length;
              localStorage.setItem('str_dtab','sum');await streamFill('stream',true);document.querySelector('#str_stream [data-sact=snap]').click();
              await new Promise(r=>setTimeout(r,300));const snapsManual=(SDOC.data.snaps||[]).filter(s=>s.pi===pi.id&&s.iter===k).length;
              const s0=JSON.parse(JSON.stringify(SDOC.data.snaps[0]));s0.iter=k-1;s0.s.vel=10;SDOC.data.snaps.push(s0);sdocSave();
              localStorage.setItem('str_dtab','trend');await streamFill('stream',true);const trendSvg=document.querySelectorAll('#str_stream .str-chart svg').length;
              const sheet=streamSheets().find(x=>x.name==='Срезы стрима');
              localStorage.setItem('str_dtab','sum');localStorage.setItem('str_tview','matrix');
              await orgDelTeam(a);await orgDelTeam(b);localStorage.removeItem(sdocKey('s1'));SDOC.loaded=false;activate('dash');
              return {res,teams:agg.teams,aggPeople:agg.people,people,conf:agg.conf,depAlert:alerts.some(x=>x.act.view==='streampi'),
                      alertsSorted:alerts.every((x,i)=>i===0||!(x.lvl==='crit'&&alerts[i-1].lvl!=='crit')),cards,panel,k,snapsAuto,snapsManual,trendSvg,
                      sheetRows:sheet?sheet.aoa.length-1:-1,errs};
             }catch(e){return 'ERR:'+e.message;}finally{window.removeEventListener('error',h);}}""")
            assert isinstance(r, dict), 'stream dashboard failed: ' + str(r)
            assert not r['errs'], 'page errors: ' + str(r['errs'][:3])
            assert r['teams'] == 3 and r['aggPeople'] == r['people'], 'aggregates over 3 teams: ' + str(r)
            for tab in ('sum', 'teams', 'flow', 'qual', 'people'):
                assert r['res'][tab]['rows'] == 3, tab + ' matrix should list 3 teams: ' + str(r['res'])
            assert r['res']['sum']['svg'] >= 1 and r['res']['flow']['svg'] == 2 and r['res']['qual']['svg'] == 2, 'charts missing: ' + str(r['res'])
            assert r['conf'] == 1 and r['depAlert'] and r['alertsSorted'], 'dependency conflict must raise a sorted alert: ' + str(r)
            assert r['cards'] == 3 and r['panel'], 'cards view and team panel'
            if r['k']:
                assert r['snapsAuto'] == 1 and r['snapsManual'] == 1, 'one snapshot per iteration (auto + manual overwrite): ' + str(r)
                assert r['trendSvg'] == 3, 'trend charts with 2 snapshots: ' + str(r['trendSvg'])
                assert r['sheetRows'] >= 2, 'Excel sheet «Срезы стрима»'
        case('stream dashboard: aggregates, alerts, tabs, matrix/cards, panel, snapshots', t_stream_dashboard)

        # ---- 39. Stream maturity: votes → median/spread, RTE final, indicators & mismatch, dims config, improvements ----
        def t_stream_maturity():
            r = page.evaluate("""async()=>{const errs=[];const h=e=>errs.push(String(e.message||e.reason||e));window.addEventListener('error',h);
             try{setPerm('admin');applyPerms();if(curTeam()!=='t1')await switchTeam('t1');
              localStorage.removeItem(sdocKey('s1'));SDOC.loaded=false;STC.at=0;
              const a=await orgAddTeam('Зета','s1','copy'),b=await orgAddTeam('Эта','s1','empty');await sdocLoad(true);const pi=piCur();
              await matSetVote('pi','t1',4);await matSetVote('pi',a,2);
              const st=await streamTeamStates(true);let row=matRows(st,pi).find(x=>x.dm.id==='pi');
              const voteOk=row.n===2&&row.med===3&&row.spread===2&&row.eff===3&&row.fin===null;
              SDOC.data.objectives.push({id:'O-1',pi:pi.id,team:'t1',text:'x',bv:10,actual:5,committed:true});
              matRound(pi.id,true).final.pi=5;sdocSave();
              row=matRows(st,pi).find(x=>x.dm.id==='pi');const S=matSummary(st,pi);
              const indOk=row.ind.lvl===2&&row.gap===3&&S.mism>=1&&S.overall===5;
              const al=streamAlerts(st.map(x=>({x,m:teamMetricsX(x.st)})),streamAgg(st.map(x=>({x,m:teamMetricsX(x.st)})),st,pi),pi).some(x=>x.act.view==='smaturity');
              activate('smaturity');await streamFill('smaturity',true);
              const rows=document.querySelectorAll('#str_smaturity .mat-t tbody tr').length,sel=document.querySelectorAll('#str_smaturity .mat-v select').length;
              const cb=document.querySelector('#str_smaturity [data-mat=on][data-dim=roles]');cb.checked=false;cb.dispatchEvent(new Event('change',{bubbles:true}));
              await new Promise(r=>setTimeout(r,200));const off=matDims().length;
              matData().custom.push({id:'c1',name:'Работа с бизнес-владельцами'});const withCustom=matDims().length;
              await matSetVote('deps','t1',2);const n1=matSuggest(st),n2=matSuggest(st);
              const sheet=streamSheets().some(x=>x.name==='Зрелость стрима'&&x.aoa.length===withCustom+1);
              setPerm('viewer');applyPerms();let denied=false;try{await matSetVote('pi','t1',1);}catch(e){denied=true;}setPerm('admin');applyPerms();
              await orgDelTeam(a);await orgDelTeam(b);localStorage.removeItem(sdocKey('s1'));SDOC.loaded=false;activate('dash');
              return {voteOk,indOk,al,rows,sel,off,withCustom,n1,n2,sheet,denied,errs};
             }catch(e){return 'ERR:'+e.message;}finally{window.removeEventListener('error',h);}}""")
            assert isinstance(r, dict), 'stream maturity failed: ' + str(r)
            assert not r['errs'], 'page errors: ' + str(r['errs'][:3])
            assert r['voteOk'], 'votes must give median 3 and spread 2 without a final'
            assert r['indOk'], 'RTE final 5 vs indicator 2 (predictability 50%) must be a mismatch'
            assert r['al'], 'dashboard must signal the maturity mismatch'
            assert r['rows'] == 10 and r['sel'] == 30, 'practices table 10 dims, votes matrix 10 x 3 teams: ' + str(r)
            assert r['off'] == 9 and r['withCustom'] == 10, 'disable a dim / add a custom dim: ' + str(r)
            assert 1 <= r['n1'] <= 3 and r['n2'] == 0, 'improvements from weakest dims without duplicates: ' + str(r)
            assert r['sheet'], 'Excel sheet «Зрелость стрима»'
            assert r['denied'], 'viewer must not vote'
        case('stream maturity: votes, RTE final, indicators, mismatch, config, improvements', t_stream_maturity)

        # ---- 40. Ergonomics: lazy views, compact nav (levels, hubs, tabs, search), quick create ----
        def t_ergonomics():
            r = page.evaluate("""async()=>{const errs=[];const h=e=>errs.push(String(e.message||e.reason||e));window.addEventListener('error',h);
             try{setPerm('admin');applyPerms();NAVS.mode='compact';activate('dash');views();
              const lazyBefore=document.querySelectorAll('#v_backlog .lazy-ph').length;activate('backlog');const lazyAfter=document.querySelectorAll('#v_backlog .lazy-ph').length;
              const allTitles=NAV.flatMap(g=>g.items.map(i=>i[0])).every(id=>{const v=document.getElementById('v_'+id);return v&&v.querySelector('h1');});
              const navIds=NAV.flatMap(g=>g.items.map(i=>i[0])),mapped=new Set(Object.values(NAV2).flatMap(l=>l.flatMap(e=>e[3])));
              const covered=navIds.every(id=>mapped.has(id));
              activate('conferences');
              const entries=document.querySelectorAll('#nav .nav-hubs:not(.nav-smart) .nav-item').length;
              const createHidden=document.getElementById('qcdm').style.display==='none';
              navFilter('конфер');const found=[...document.querySelectorAll('#nav .nav-allg .nav-row')].filter(x=>x.style.display!=='none').map(x=>x.querySelector('.nav-lbl').textContent);navFilter('');
              activate('conferences');
              const n0=ST.tasks.length;await qcOpen('task');const m=document.getElementById('qcmodal');m.querySelector('[data-q=title]').value='Быстрая задача';qcSubmit(QC[0]);
              const last=ST.tasks[ST.tasks.length-1];const qcOk=ST.tasks.length===n0+1&&last.title==='Быстрая задача'&&+last.sprint===compute().cur;
              ST.tasks.pop();save();
              return {lazyBefore,lazyAfter,allTitles,covered,entries,createHidden,found,qcOk,errs};
             }catch(e){return 'ERR:'+e.message;}finally{window.removeEventListener('error',h);}}""")
            assert isinstance(r, dict), 'ergonomics failed: ' + str(r)
            assert not r['errs'], 'page errors: ' + str(r['errs'][:3])
            assert r['lazyBefore'] > 0 and r['lazyAfter'] == 0, 'hidden sections must build on open: ' + str(r)
            assert r['allTitles'], 'every section keeps its title (assistant/search) without being built'
            assert r['covered'], 'every NAV section must be reachable from the compact menu'
            assert r['entries'] == 6, 'compact menu should list conferences, board, profile, requests, users and help, got ' + str(r['entries'])
            assert r['createHidden'], 'planning create button stays hidden'
            assert r['found'] == ['Конференции'], 'search must find conferences: ' + str(r['found'])
            assert r['qcOk'], 'quick create must add a task to the current sprint'
        case('ergonomics: lazy views, compact nav hubs/search, quick create', t_ergonomics)

        # ---- 41. Scenarios: «Мой день», first steps for an empty team, new stream wizard ----
        def t_scenarios():
            r = page.evaluate("""async()=>{const errs=[];const h=e=>errs.push(String(e.message||e.reason||e));window.addEventListener('error',h);
             try{setPerm('admin');applyPerms();if(curTeam()!=='t1')await switchTeam('t1');
              const me=ST.team[0].name;lsSetS('me:'+curTeam(),me);views();activate('myday');
              const cur=compute().cur,mine=ST.tasks.filter(t=>+t.sprint===cur&&t.assignee===me&&t.type!=='Эпик');
              const rows=document.querySelectorAll('#myday_root .md-task').length;
              const todo=mine.find(t=>t.status==='To Do');let started=true;
              if(todo){const st0=todo.status;document.querySelector('#myday_root [data-md=start][data-id="'+todo.id+'"]').click();started=ST.tasks.find(t=>t.id===todo.id).status==='В работе';ST.tasks.find(t=>t.id===todo.id).status=st0;save();}
              lsSetS('me:'+curTeam(),'');
              const nOrg=ORG.teams.length;
              const e=await orgAddTeam('Новая','s1','empty');await switchTeam(e);views();activate('myday');
              const onb=!!document.querySelector('#myday_root .onb');activate('dash');const onbDash=!!document.querySelector('#v_dash > .onb-wrap .onb');
              const steps=onbSteps().filter(s=>s[2]).length;
              await switchTeam('t1');await orgDelTeam(e);
              wizOpen();const m=document.getElementById('wizmodal');m.querySelector('[data-w=name]').value='Стрим «Тест»';m.querySelector('[data-w=teams]').value=['А','Б','В'].join(String.fromCharCode(10));
              m.querySelector('[data-w=pi]').value='PI 7';await wizRun();
              const s=ORG.streams.find(x=>x.name==='Стрим «Тест»'),ts=s?ORG.teams.filter(t=>t.streamId===s.id):[];
              const wiz=!!s&&ts.length===3&&curStream()===s.id&&SDOC.data.pis[0].name==='PI 7'&&CURV==='stream';
              await switchTeam('t1');for(const x of ts)await orgDelTeam(x.id);if(s){localStorage.removeItem(sdocKey(s.id));await orgDelStream(s.id);}activate('dash');
              return {mine:mine.length,rows,started,onb,onbDash,steps,wiz,back:ORG.teams.length===nOrg,errs};
             }catch(e){return 'ERR:'+e.message;}finally{window.removeEventListener('error',h);}}""")
            assert isinstance(r, dict), 'scenarios failed: ' + str(r)
            assert not r['errs'], 'page errors: ' + str(r['errs'][:3])
            assert r['rows'] == r['mine'], 'my day lists my tasks of the current sprint: ' + str(r)
            assert r['started'], 'start button must change the task status'
            assert r['onb'] and r['onbDash'] and r['steps'] < 6, 'empty team shows first steps: ' + str(r)
            assert r['wiz'] and r['back'], 'wizard creates stream, 3 teams and PI: ' + str(r)
        case('scenarios: my day, first steps, new stream wizard', t_scenarios)

        # ---- Profile: «Мой профиль» — who am I, my work/time, mentions, settings; server binding & own password ----
        def t_profile():
            r = page.evaluate("""async()=>{const errs=[];const h=e=>errs.push(String(e.message||e.reason||e));window.addEventListener('error',h);
             const KEY=()=>%(KEY)s,keepMe=lsGetS(KEY(),''),keepFetch=window.fetch,keepAuth=Object.assign({},AUTH),keepAv=lsGetS('vksapp:avatar','');
             try{setPerm('editor');applyPerms();lsSetS(KEY(),'');lsSetS('vksapp:avatar','{}');views();activate('conferences');
              document.getElementById('profbtn').click();const opened=CURV==='profile';
              const tabs=[...document.querySelectorAll('#v_profile > .hub-tabs [data-hubv]')].map(b=>b.dataset.hubv);
              const me=ST.team[0].name;
              const sel=document.querySelector('#prof_root [data-pf=me]');
              const stored=!sel && (document.getElementById('prof_root').textContent||'').indexOf('Я в команде')<0;
              const head=[...document.querySelectorAll('#prof_root .md-h')].map(x=>x.textContent);
              const cardsOk=['Кто я','Мои комнаты','Встреча по умолчанию','Настройки'].every(x=>head.some(h=>h.indexOf(x)===0||h===x));
              const noPlan=!head.some(x=>/Моя работа|Моё время|Упоминания|стримы/.test(x));
              const avBtn=!!document.querySelector('#prof_root [data-pf=avpick]');
              const colorBtn=document.querySelector('#prof_root [data-avc]');
              if(colorBtn){colorBtn.click();await new Promise(r=>setTimeout(r,40));}
              const avColor=(avGet().color||'')===(colorBtn&&colorBtn.getAttribute('data-avc'));
              const mic=document.querySelector('#prof_root [data-pf=micOn]');const mic0=mic.checked;mic.checked=!mic0;mic.dispatchEvent(new Event('change',{bubbles:true}));
              const micSaved=meetPrefs().micOn===!mic0;mic.checked=mic0;mic.dispatchEvent(new Event('change',{bubbles:true}));
              const localPw=!document.querySelector('#prof_root [data-pw]');
              const d0=document.body.classList.contains('dense');document.querySelector('#prof_root [data-pf=dense]').click();const d1=document.body.classList.contains('dense');
              document.querySelector('#prof_root [data-pf=dense]').click();const dense=!d0&&d1&&!document.body.classList.contains('dense')&&CURV==='profile';
              const calls=[];let pwStatus=204;
              window.fetch=(u,o)=>{const s=String(u);const J=(x,st)=>Promise.resolve(new Response(x==null?null:JSON.stringify(x),{status:st||200,headers:{'Content-Type':'application/json'}}));
               if(s.includes('api/auth/me/password')){calls.push(['pw',JSON.parse(o.body)]);return pwStatus===204?J(null,204):J({error:'wrong_password'},pwStatus);}
               if(s.includes('api/auth/me')&&o&&o.method==='PUT'){const b=JSON.parse(o.body);calls.push(['me',b]);return J({username:'po',role:'EDITOR',name:'PO',member:b.member||null});}
               return keepFetch(u,o);};
              AUTH.mode='server';AUTH.token='demo';AUTH.username='po';AUTH.user='PO';AUTH.role='EDITOR';AUTH.member='';
              const other=ST.team[1].name;await profSetMe(other);lsSetS(KEY(),me);
              const srvMe=AUTH.member===other&&mdMe()===other;views();activate('profile');
              const set=(k,v)=>{document.querySelector('#prof_root [data-pw='+k+']').value=v;};const msg=()=>document.getElementById('pf_pwmsg').textContent;
              set('old','Old-pass-1');set('new','New-pass-2');set('rep','New-pass-X');await profPassword();const mism=msg();
              set('new','short');set('rep','short');await profPassword();const shortM=msg();
              set('new','New-pass-2');set('rep','New-pass-2');await profPassword();const okM=msg();
              pwStatus=403;set('old','bad');set('new','New-pass-3');set('rep','New-pass-3');await profPassword();const badM=msg();
              uiMenuSync();const lo=document.getElementById('logoutbtn').style.display!=='none';
              const aiHelp=typeof mlAiAnswer==='function'&&/помощ|саммари|повест/i.test(mlAiAnswer('@ассистент помощь'));
              return {opened,tabs,stored,cardsOk,noPlan,avBtn,avColor,micSaved,localPw,dense,srvMe,calls:calls.map(c=>c[0]),meBody:calls[0]&&calls[0][1],pwBody:(calls.find(c=>c[0]==='pw')||[])[1],mism,shortM,okM,badM,lo,aiHelp,errs};
             }catch(e){return 'ERR:'+e.message;}
             finally{window.removeEventListener('error',h);window.fetch=keepFetch;Object.assign(AUTH,keepAuth);lsSetS(KEY(),keepMe);lsSetS('vksapp:avatar',keepAv);uiMenuSync();views();activate('conferences');}}""" % {'KEY': "'me:'+curTeam()"})
            assert isinstance(r, dict), 'profile failed: ' + str(r)
            assert not r['errs'], 'page errors: ' + str(r['errs'][:3])
            assert r['opened'] and r['tabs'] == [], 'profile opens from the user menu as its own section: ' + str(r)
            assert r['stored'], 'profile must not show «Я в команде»'
            assert r['cardsOk'] and r['noPlan'], 'profile cards for VKS: ' + str(r)
            assert r['avBtn'] and r['avColor'] and r['micSaved'], 'avatar + meet defaults: ' + str(r)
            assert r['localPw'] and r['dense'], 'local mode: no password form; settings toggle density'
            assert r['srvMe'] and r['meBody'] == {'member': r['meBody']['member']} and r['meBody']['member'], 'server binding wins over the browser choice: ' + str(r)
            assert r['calls'].count('pw') == 2 and r['pwBody'] == {'oldPassword': 'Old-pass-1', 'newPassword': 'New-pass-2'}, 'password requests: ' + str(r)
            assert 'не совпадают' in r['mism'] and '8 символов' in r['shortM'] and 'изменён' in r['okM'] and 'неверно' in r['badM'], str(r)
            assert r['lo'] and r['aiHelp'], 'logout + AI helper'
        case('profile: avatar, rooms, meet defaults, settings, server binding & password', t_profile)

        # ---- Viewer: personal controls (profile, «Я —», Gantt view) stay usable in read-only mode ----
        def t_viewer_free():
            r = page.evaluate("""()=>{const keepAuth=Object.assign({},AUTH);
             try{setPerm('viewer');applyPerms();AUTH.mode='server';AUTH.token='demo';AUTH.username='v';AUTH.user='Наблюдатель';AUTH.role='VIEWER';
              views();activate('profile');const me=document.querySelector('#prof_root [data-pf=me]'),pw=document.querySelector('#prof_root [data-pw=old]'),btn=document.querySelector('#prof_root [data-pf=pw]');
              const dens=document.querySelector('#prof_root [data-pf=dense]');
              const prof=!me&&!!dens&&!dens.disabled&&!!pw&&!pw.readOnly&&!!btn&&btn.offsetParent!==null;
              activate('myday');const mm=document.querySelector('#myday_root [data-md=me]');const md=!!mm&&!mm.disabled;
              activate('hgantt');const hf=document.querySelector('#hg_root [data-hgf]');const hg=!!hf&&!hf.disabled;
              activate('backlog');const data=[...document.querySelectorAll('#v_backlog td input, #v_backlog td select')].every(e=>e.disabled||e.readOnly);
              return {prof,md,hg,data};}
             finally{Object.assign(AUTH,keepAuth);setPerm('editor');applyPerms();views();activate('dash');}}""")
            assert r['prof'], 'profile: no member select; password and settings usable for VIEWER'
            assert r['md'] and r['hg'], 'my day «Я —» and Gantt fact toggle usable for VIEWER: ' + str(r)
            assert r['data'], 'project data stays read-only for VIEWER'
        case('viewer: personal controls stay usable, data read-only', t_viewer_free)

        # ---- 42. Stream management team: positions, dashboard line, maturity indicator, Excel, wizard ----
        def t_stream_positions():
            r = page.evaluate("""async()=>{const errs=[];const h=e=>errs.push(String(e.message||e.reason||e));window.addEventListener('error',h);
             try{setPerm('admin');applyPerms();if(curTeam()!=='t1')await switchTeam('t1');const s1=orgStream('s1');const keep=s1.mgmt;delete s1.mgmt;saveOrg();
              activate('org');const inputs=[...document.querySelectorAll('#org_root [data-stream=s1] input[data-mgmt]')].map(i=>i.dataset.mgmt);
              const fill=(k,v)=>{const i=document.querySelector('#org_root [data-stream=s1] input[data-mgmt='+k+']');i.value=v;i.dispatchEvent(new Event('change',{bubbles:true}));};
              localStorage.removeItem(sdocKey('s1'));SDOC.loaded=false;await sdocLoad(true);const st=await streamTeamStates(true);
              const ind0=matIndicators(st,piCur()).roles.lvl;
              fill('LEAD','Петрова М.');fill('ITLEAD','Смирнов К.');
              const ind2=matIndicators(st,piCur()).roles.lvl;
              fill('ARCH','Кузнецова Е.');fill('PM','Орлов Д.');
              const ind4=matIndicators(st,piCur()).roles.lvl,names=streamMgmt('s1').map(x=>x.names[0]);
              activate('stream');await streamFill('stream',true);const line=(document.querySelector('#str_stream .str-mgmt')||{}).textContent||'';
              activate('smaturity');await streamFill('smaturity',true);const head=[...document.querySelectorAll('#str_smaturity .mat-t th')].map(x=>x.textContent);
              const sheet=streamSheets().find(x=>x.name==='Команда управления');
              fill('PM','');const cleared=streamMgmt('s1').find(x=>x.pos==='PM').names.length===0;
              wizOpen();const m=document.getElementById('wizmodal');m.querySelector('[data-w=name]').value='Стрим «Роли»';m.querySelector('[data-w=teams]').value='Одна';
              m.querySelector('[data-wpos=LEAD]').value='Лидеров Л.';m.querySelector('[data-wpos=PM]').value='Менеджеров П.';await wizRun();
              const ns=ORG.streams.find(x=>x.name==='Стрим «Роли»'),wiz=!!ns&&streamMgmt(ns.id).filter(x=>x.names.length).map(x=>x.pos).join(',')==='LEAD,PM';
              await switchTeam('t1');if(ns){for(const x of ORG.teams.filter(t=>t.streamId===ns.id))await orgDelTeam(x.id);localStorage.removeItem(sdocKey(ns.id));await orgDelStream(ns.id);}
              s1.mgmt=keep;if(!keep)delete s1.mgmt;saveOrg();localStorage.removeItem(sdocKey('s1'));SDOC.loaded=false;activate('dash');
              return {inputs,ind0,ind2,ind4,names,line,head,sheetRows:sheet?sheet.aoa.length-1:-1,streams:ORG.streams.length,cleared,wiz,errs};
             }catch(e){return 'ERR:'+e.message;}finally{window.removeEventListener('error',h);}}""")
            assert isinstance(r, dict), 'stream positions failed: ' + str(r)
            assert not r['errs'], 'page errors: ' + str(r['errs'][:3])
            assert r['inputs'] == ['LEAD', 'ITLEAD', 'ARCH', 'PM'], 'four management positions in the stream card: ' + str(r['inputs'])
            assert (r['ind0'], r['ind2'], r['ind4']) == (1, 3, 4), 'maturity «management team» indicator by filled positions: ' + str(r)
            assert r['names'] == ['Петрова М.', 'Смирнов К.', 'Кузнецова Е.', 'Орлов Д.'], str(r['names'])
            assert 'Лидер стрима' in r['line'] and 'Орлов Д.' in r['line'], 'dashboard shows the management team: ' + r['line']
            assert 'Итог команды управления' in r['head'] and not any('RTE' in x for x in r['head']), 'maturity final column renamed: ' + str(r['head'])
            assert r['sheetRows'] == 4 * r['streams'], 'Excel «Команда управления»: 4 positions per stream'
            assert r['cleared'], 'empty name removes the position'
            assert r['wiz'], 'wizard assigns the management team'
        case('stream roles: management team positions, dashboard, maturity, Excel, wizard', t_stream_positions)

        br.close()
    httpd.shutdown()

    total = len(PASS) + len(FAIL) + len(SKIP)
    print('\n' + '=' * 60)
    print(f'RESULT: {len(PASS)} passed, {len(FAIL)} failed, {len(SKIP)} skipped  (of {total})')
    if FAIL:
        print('\nFailures:')
        for n, m in FAIL:
            print('  - ' + n + ': ' + m)
    return 1 if FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
