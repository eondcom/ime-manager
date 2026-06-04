#!/usr/bin/env python3
"""IME & USB 장치 관리"""

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib, Gdk

import os, re, glob, subprocess, tempfile, threading, shutil, sys

# ── 상수 ────────────────────────────────────────────────────────────────────

VERSION = "1.2.0"
APP_DIR = os.path.dirname(os.path.abspath(__file__))

IME_LIST = ['ibus', 'fcitx5', 'kime']

IME_PACKAGES = {
    'ibus':   ['ibus', 'ibus-hangul'],
    'fcitx5': ['fcitx5', 'fcitx5-hangul'],
    'kime':   ['kime'],
}

ENV_VALUES = {
    'ibus':   {'GTK_IM_MODULE': 'ibus',  'QT_IM_MODULE': 'ibus',  'XMODIFIERS': '@im=ibus',
               'INPUT_METHOD': 'ibus',   'SDL_IM_MODULE': 'ibus', 'GLFW_IM_MODULE': 'ibus'},
    'fcitx5': {'GTK_IM_MODULE': 'fcitx', 'QT_IM_MODULE': 'fcitx', 'XMODIFIERS': '@im=fcitx',
               'INPUT_METHOD': 'fcitx5', 'SDL_IM_MODULE': 'fcitx','GLFW_IM_MODULE': 'fcitx'},
    'kime':   {'GTK_IM_MODULE': 'kime',  'QT_IM_MODULE': 'kime',  'XMODIFIERS': '@im=kime',
               'INPUT_METHOD': 'kime',   'SDL_IM_MODULE': 'kime', 'GLFW_IM_MODULE': 'kime'},
}

IME_PROC = {'ibus': 'ibus-daemon', 'fcitx5': 'fcitx5', 'kime': 'kime'}

KNOWN_DEVICES = {'047d': 'Kensington', '0853': 'Topre / Realforce'}

XHCI_PCI = '0000:00:14.0'   # xhci_hcd 컨트롤러 PCI 주소

# ── 헬퍼 ────────────────────────────────────────────────────────────────────

def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)

def pgrep(name):
    return run(['pgrep', '-x', name]).returncode == 0

def pkexec(*cmd):
    r = subprocess.run(['pkexec', *cmd])
    return r.returncode == 0

def pkexec_script(script_body):
    """임시 스크립트를 pkexec로 실행. 완료 후 파일 삭제."""
    with tempfile.NamedTemporaryFile(
            mode='w', suffix='.sh', prefix='/tmp/ime_mgr_',
            delete=False) as f:
        f.write('#!/bin/sh\n' + script_body)
        path = f.name
    os.chmod(path, 0o755)
    r = subprocess.run(['pkexec', path])
    try:
        os.unlink(path)
    except OSError:
        pass
    return r.returncode == 0

def _sysfs(path):
    try:
        return open(path).read().strip()
    except OSError:
        return ''

# ── IME ─────────────────────────────────────────────────────────────────────

def read_ime_from_env():
    try:
        txt = open('/etc/environment').read()
        m = re.search(r'^GTK_IM_MODULE=(\S+)', txt, re.MULTILINE)
        if m:
            v = m.group(1)
            if 'fcitx' in v: return 'fcitx5'
            if 'kime'  in v: return 'kime'
            if 'ibus'  in v: return 'ibus'
    except OSError:
        pass
    return 'ibus'

def ime_installed(ime):
    # kime: dpkg에 없는 경우도 있으므로 which도 확인
    if ime == 'kime':
        if shutil.which('kime'):
            return True
        r = run(['dpkg', '-l', 'kime'])
        return any(l.startswith('ii') for l in r.stdout.splitlines())
    for pkg in IME_PACKAGES[ime]:
        r = run(['dpkg', '-l', pkg])
        if not any(l.startswith('ii') for l in r.stdout.splitlines()):
            return False
    return True

def ime_running(ime):
    return pgrep(IME_PROC[ime])

def install_ime_pkgs(ime):
    ok = pkexec('apt-get', 'install', '-y', *IME_PACKAGES[ime])
    return ok, ('설치 완료' if ok else '설치 실패 또는 취소')

def apply_ime(ime):
    try:
        txt = open('/etc/environment').read()
    except OSError:
        txt = ''

    for key, val in ENV_VALUES[ime].items():
        pat = rf'^{re.escape(key)}=.*'
        line = f'{key}={val}'
        if re.search(pat, txt, re.MULTILINE):
            txt = re.sub(pat, line, txt, flags=re.MULTILINE)
        else:
            txt += f'\n{line}'

    with tempfile.NamedTemporaryFile(mode='w', suffix='.env', delete=False) as f:
        f.write(txt); tmp = f.name

    if not pkexec('cp', tmp, '/etc/environment'):
        os.unlink(tmp)
        return False, '/etc/environment 수정 취소됨'
    os.unlink(tmp)

    # 다른 IME 데몬 종료
    for other in IME_LIST:
        if other != ime and pgrep(IME_PROC[other]):
            run(['pkill', '-x', IME_PROC[other]])

    if ime == 'ibus':
        # fcitx5 서비스 비활성화 후 ibus 활성화
        run(['systemctl', '--user', 'disable', '--now', 'fcitx5-korean.service'])
        run(['systemctl', '--user', 'enable', '--now', 'ibus.service'])
        if not pgrep('ibus-daemon'):
            subprocess.Popen(['ibus-daemon', '--replace', '--xim'], start_new_session=True)
    elif ime == 'fcitx5':
        # ibus 서비스 비활성화 후 fcitx5 활성화
        run(['systemctl', '--user', 'disable', '--now', 'ibus.service'])
        run(['systemctl', '--user', 'enable', 'fcitx5-korean.service'])
        if pgrep('fcitx5'):
            run(['pkill', '-x', 'fcitx5'])
            import time; time.sleep(1)
        subprocess.Popen(['fcitx5', '-d', '--replace'], start_new_session=True)
    elif ime == 'kime':
        # ibus/fcitx5 서비스 모두 비활성화
        run(['systemctl', '--user', 'disable', '--now', 'ibus.service'])
        run(['systemctl', '--user', 'disable', '--now', 'fcitx5-korean.service'])
        subprocess.Popen(['kime'], start_new_session=True)

    return True, f'{ime} 적용 완료. 앱 재시작 또는 로그아웃 후 완전히 반영됩니다.'

# ── USB ─────────────────────────────────────────────────────────────────────

def get_usb_devices():
    devices = []
    for vf in sorted(glob.glob('/sys/bus/usb/devices/*/idVendor')):
        base = os.path.dirname(vf)
        name = os.path.basename(base)
        if ':' in name:
            continue
        try:
            vid  = open(vf).read().strip()
            pid  = _sysfs(f'{base}/idProduct')
            mfr  = _sysfs(f'{base}/manufacturer')
            prod = _sysfs(f'{base}/product')
            spd  = _sysfs(f'{base}/speed')
            display = f'{mfr} {prod}'.strip() or f'{vid}:{pid}'
            devices.append({
                'sysfs': base, 'name': name,
                'vid': vid, 'pid': pid,
                'display': display, 'speed': spd,
                'highlight': KNOWN_DEVICES.get(vid, ''),
                'error': False,
            })
        except OSError:
            continue
    return devices

def get_failed_ports():
    """최근 journalctl에서 USB 열거 실패 포트 목록 반환."""
    r = run(['journalctl', '-k', '-n', '200', '--no-pager'])
    failed = []
    seen = set()
    for line in r.stdout.splitlines():
        if 'unable to enumerate USB device' in line:
            m = re.search(r'usb (\S+):', line)
            port = m.group(1) if m else '?'
            if port not in seen:
                seen.add(port)
                failed.append(port)
    return failed

# ── 업데이트 ────────────────────────────────────────────────────────────────

def get_remote_version():
    """GitHub에서 최신 버전 태그 조회. 실패 시 None."""
    r = run(['git', '-C', APP_DIR, 'fetch', '--tags', 'origin'], timeout=10)
    if r.returncode != 0:
        return None
    r2 = run(['git', '-C', APP_DIR, 'tag', '--sort=-version:refname'])
    tags = [t.strip() for t in r2.stdout.splitlines() if t.strip()]
    return tags[0] if tags else None

def get_local_commit():
    r = run(['git', '-C', APP_DIR, 'rev-parse', '--short', 'HEAD'])
    return r.stdout.strip() if r.returncode == 0 else '?'

def get_remote_commit():
    r = run(['git', '-C', APP_DIR, 'rev-parse', '--short', 'origin/main'])
    return r.stdout.strip() if r.returncode == 0 else '?'

def do_git_pull():
    """git pull 실행. (업데이트 있음, 메시지) 반환."""
    r = run(['git', '-C', APP_DIR, 'pull', '--ff-only', 'origin', 'main'], timeout=30)
    updated = 'Already up to date' not in r.stdout and r.returncode == 0
    msg = r.stdout.strip() or r.stderr.strip() or '오류'
    return updated, msg

def restart_app():
    os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)])

def retrigger_device(sysfs_path):
    return pkexec('udevadm', 'trigger', '--action=add', sysfs_path)

def retrigger_all():
    return pkexec('udevadm', 'trigger', '--action=add', '--subsystem-match=usb')

def xhci_reset():
    """xHCI 컨트롤러 언바인드 → 재바인드 (전체 USB 재초기화)."""
    script = (
        f'echo {XHCI_PCI} > /sys/bus/pci/drivers/xhci_hcd/unbind\n'
        'sleep 2\n'
        f'echo {XHCI_PCI} > /sys/bus/pci/drivers/xhci_hcd/bind\n'
    )
    return pkexec_script(script)

def ktrackball_status():
    r = run(['systemctl', 'is-active', 'ktrackball.service'])
    active = r.stdout.strip() == 'active'
    pid = ''
    if active:
        r2 = run(['pgrep', '-f', 'trackball_mapper'])
        pid = r2.stdout.strip().split('\n')[0]
    return active, pid

def restart_ktrackball():
    return pkexec('systemctl', 'restart', 'ktrackball.service')

# ── CSS ──────────────────────────────────────────────────────────────────────

CSS = b"""
window { background: #f5f8fc; }
.card {
    background: white;
    border-radius: 12px;
    border: 1px solid #e3e9f1;
    padding: 16px 18px;
}
.section-title { font-size: 13px; font-weight: 800; color: #25303f; }
.sub-label      { font-size: 11px; color: #8896aa; }
.status-ok      { color: #3a9142; font-size: 12px; }
.status-err     { color: #e53e3e; font-size: 12px; }
.status-warn    { color: #d97706; font-size: 12px; }
.status-dim     { color: #6b7688; font-size: 12px; }
.hl-row         { background: #f0fdf4; }
.hl-label       { color: #166534; font-weight: 700; font-size: 12px; }
.err-row        { background: #fff5f5; }
.err-label      { color: #c53030; font-weight: 700; font-size: 12px; }
.kbd-area text  { font-family: monospace; font-size: 13px; }
.btn-primary { background: #17b3c4; color: white; border-radius: 8px; border: none; font-weight: 700; padding: 6px 18px; }
.btn-primary:hover    { background: #0e94a3; }
.btn-primary:disabled { opacity: 0.5; }
.btn-success { background: #22c55e; color: white; border-radius: 8px; border: none; font-weight: 700; padding: 6px 18px; }
.btn-success:hover { background: #16a34a; }
.btn-danger  { background: #ff5a5f; color: white; border-radius: 8px; border: none; font-weight: 700; padding: 6px 16px; }
.btn-danger:hover  { background: #f43f5e; }
.btn-warn    { background: #f59e0b; color: white; border-radius: 8px; border: none; font-weight: 700; padding: 6px 18px; }
.btn-warn:hover    { background: #d97706; }
.btn-ghost   { background: #eef3f9; color: #6b7688; border-radius: 8px; border: 1px solid #e3e9f1; font-weight: 600; padding: 6px 14px; }
.btn-ghost:hover   { background: #e3e9f1; }
.btn-sm      { padding: 3px 10px; font-size: 11px; border-radius: 6px; }
.radio-label { font-size: 13px; color: #25303f; }
"""

def _sc(widget, kind):
    ctx = widget.get_style_context()
    for c in ('status-ok','status-err','status-warn','status-dim'):
        ctx.remove_class(c)
    ctx.add_class(f'status-{kind}')

# ── GUI ──────────────────────────────────────────────────────────────────────

class App(Gtk.Window):
    def __init__(self):
        super().__init__(title=f'IME & USB 장치 관리  v{VERSION}')
        self.set_border_width(14)
        self.set_default_size(500, -1)
        self.set_resizable(True)
        self.connect('destroy', Gtk.main_quit)

        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add(root)
        root.pack_start(self._build_update_card(), False, False, 0)
        root.pack_start(self._build_ime_card(), False, False, 0)
        root.pack_start(self._build_kbd_test_card(), False, False, 0)
        root.pack_start(self._build_usb_card(), True, True, 0)

        self._refresh_ime_status()
        self._scan_usb()
        GLib.timeout_add_seconds(30, self._auto_refresh)
        self.show_all()

    # ══════════════════════════════════════════════════════════════════
    # 업데이트 카드
    # ══════════════════════════════════════════════════════════════════

    def _build_update_card(self):
        card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        card.get_style_context().add_class('card')
        card.set_margin_bottom(0)

        local_commit = get_local_commit()
        info = Gtk.Label(label=f'버전 v{VERSION}  ({local_commit})', xalign=0)
        info.get_style_context().add_class('sub-label')
        card.pack_start(info, True, True, 0)

        self._update_msg = Gtk.Label(label='', xalign=1)
        self._update_msg.get_style_context().add_class('sub-label')
        card.pack_start(self._update_msg, False, False, 0)

        self._update_btn = Gtk.Button(label='업데이트 확인')
        self._update_btn.get_style_context().add_class('btn-ghost')
        self._update_btn.get_style_context().add_class('btn-sm')
        self._update_btn.connect('clicked', self._on_check_update)
        card.pack_end(self._update_btn, False, False, 0)

        return card

    def _on_check_update(self, btn):
        btn.set_sensitive(False)
        btn.set_label('확인 중…')
        self._update_msg.set_text('')

        def worker():
            local = get_local_commit()
            # fetch 먼저
            run(['git', '-C', APP_DIR, 'fetch', 'origin', 'main'], timeout=10)
            remote = get_remote_commit()
            if local == remote:
                GLib.idle_add(self._on_update_checked, False, '최신 버전입니다')
            else:
                GLib.idle_add(self._on_update_checked, True, f'업데이트 있음  {local} → {remote}')

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_checked(self, has_update, msg):
        self._update_msg.set_text(msg)
        if has_update:
            self._update_btn.set_label('지금 업데이트')
            self._update_btn.get_style_context().remove_class('btn-ghost')
            self._update_btn.get_style_context().add_class('btn-primary')
            self._update_btn.connect('clicked', self._on_do_update)
        else:
            self._update_btn.set_label('업데이트 확인')
        self._update_btn.set_sensitive(True)

    def _on_do_update(self, btn):
        btn.set_sensitive(False)
        btn.set_label('업데이트 중…')

        def worker():
            updated, msg = do_git_pull()
            GLib.idle_add(self._on_update_done, updated, msg)

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_done(self, updated, msg):
        if updated:
            self._update_msg.set_text('완료 — 재시작합니다…')
            GLib.timeout_add(1200, restart_app)
        else:
            self._update_msg.set_text(f'실패: {msg[:60]}')
            self._update_btn.set_label('업데이트 확인')
            self._update_btn.set_sensitive(True)

    # ══════════════════════════════════════════════════════════════════
    # IME 카드
    # ══════════════════════════════════════════════════════════════════

    def _build_ime_card(self):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.get_style_context().add_class('card')

        title = Gtk.Label(label='한글 입력기 (IME)', xalign=0)
        title.get_style_context().add_class('section-title')
        card.pack_start(title, False, False, 0)

        self._ime_radios = {}
        self._ime_install_btns = {}
        self._ime_badges = {}

        grid = Gtk.Grid(column_spacing=10, row_spacing=5)
        prev = None
        for row, ime in enumerate(IME_LIST):
            rb = Gtk.RadioButton.new_with_label_from_widget(prev, ime)
            rb.get_style_context().add_class('radio-label')
            rb.connect('toggled', self._on_ime_toggled, ime)
            self._ime_radios[ime] = rb
            grid.attach(rb, 0, row, 1, 1)
            prev = rb

            badge = Gtk.Label(xalign=0)
            self._ime_badges[ime] = badge
            grid.attach(badge, 1, row, 1, 1)

            label = 'GitHub에서 설치' if ime == 'kime' else '설치'
            btn = Gtk.Button(label=label)
            btn.get_style_context().add_class('btn-success')
            btn.get_style_context().add_class('btn-sm')
            btn.connect('clicked', self._on_install_ime, ime)
            self._ime_install_btns[ime] = btn
            grid.attach(btn, 2, row, 1, 1)

        card.pack_start(grid, False, False, 0)

        self._ime_msg = Gtk.Label(xalign=0)
        self._ime_msg.get_style_context().add_class('status-dim')
        card.pack_start(self._ime_msg, False, False, 0)

        btn_row = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        self._ime_apply_btn = Gtk.Button(label='적용')
        self._ime_apply_btn.get_style_context().add_class('btn-primary')
        self._ime_apply_btn.connect('clicked', self._on_apply_ime)
        btn_row.pack_end(self._ime_apply_btn, False, False, 0)
        card.pack_start(btn_row, False, False, 0)

        self._selected_ime = read_ime_from_env()
        self._ime_radios[self._selected_ime].set_active(True)
        self._update_ime_badges()
        return card

    def _update_ime_badges(self):
        for ime in IME_LIST:
            installed = ime_installed(ime)
            badge = self._ime_badges[ime]
            badge.set_text('설치됨' if installed else '미설치')
            _sc(badge, 'ok' if installed else 'warn')
            self._ime_install_btns[ime].set_visible(not installed)
            self._ime_radios[ime].set_sensitive(installed)

    def _on_ime_toggled(self, btn, ime):
        if btn.get_active():
            self._selected_ime = ime
            self._refresh_ime_status()

    def _refresh_ime_status(self):
        ime = self._selected_ime
        env = read_ime_from_env()
        running = ime_running(ime)

        # 경쟁 IME 서비스 감지
        conflict = []
        if ime == 'fcitx5' and pgrep('ibus-daemon'):
            conflict.append('ibus')
        if ime == 'ibus' and pgrep('fcitx5'):
            conflict.append('fcitx5')

        env_txt = '✅ /etc/environment 일치' if ime == env else f'⚠ /etc/environment: {env}'
        daemon_txt = '✅ 데몬 실행 중' if running else '❌ 데몬 중지됨'
        conflict_txt = f'  ⚠ {", ".join(conflict)} 동시 실행 중 (충돌)' if conflict else ''
        self._ime_msg.set_text(f'{env_txt}   {daemon_txt}{conflict_txt}')
        _sc(self._ime_msg, 'warn' if conflict else ('ok' if running else 'err'))

    def _on_install_ime(self, btn, ime):
        if ime == 'kime':
            d = Gtk.MessageDialog(
                transient_for=self, modal=True,
                message_type=Gtk.MessageType.INFO,
                buttons=Gtk.ButtonsType.OK,
                text='kime 설치 방법')
            d.format_secondary_text(
                'kime는 공식 apt 저장소가 없습니다.\n'
                'https://github.com/Riey/kime/releases 에서\n'
                '.deb 패키지를 내려받아 설치하세요.\n\n'
                '터미널: sudo dpkg -i kime_*.deb')
            d.run(); d.destroy()
            return

        btn.set_sensitive(False); btn.set_label('설치 중…')

        def worker():
            ok, msg = install_ime_pkgs(ime)
            GLib.idle_add(self._on_install_done, ok, msg, ime, btn)

        threading.Thread(target=worker, daemon=True).start()

    def _on_install_done(self, ok, msg, ime, btn):
        btn.set_sensitive(True); btn.set_label('설치')
        self._ime_msg.set_text(msg)
        _sc(self._ime_msg, 'ok' if ok else 'err')
        self._update_ime_badges()

    def _on_apply_ime(self, btn):
        ime = self._selected_ime
        if not ime_installed(ime):
            self._ime_msg.set_text(f'{ime}이(가) 설치되지 않았습니다.')
            _sc(self._ime_msg, 'err'); return

        self._ime_apply_btn.set_sensitive(False)
        self._ime_apply_btn.set_label('적용 중…')
        self._ime_msg.set_text('인증 대화상자를 확인하세요…')

        def worker():
            ok, msg = apply_ime(ime)
            GLib.idle_add(self._on_apply_done, ok, msg)

        threading.Thread(target=worker, daemon=True).start()

    def _on_apply_done(self, ok, msg):
        self._ime_apply_btn.set_sensitive(True)
        self._ime_apply_btn.set_label('적용')
        self._ime_msg.set_text(msg)
        _sc(self._ime_msg, 'ok' if ok else 'err')
        GLib.timeout_add(2000, self._refresh_ime_status)

    # ══════════════════════════════════════════════════════════════════
    # 키보드 테스트 카드
    # ══════════════════════════════════════════════════════════════════

    def _build_kbd_test_card(self):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.get_style_context().add_class('card')

        hdr = Gtk.Box(spacing=8)
        title = Gtk.Label(label='키보드 테스트', xalign=0)
        title.get_style_context().add_class('section-title')
        hdr.pack_start(title, True, True, 0)

        clear_btn = Gtk.Button(label='지우기')
        clear_btn.get_style_context().add_class('btn-ghost')
        clear_btn.get_style_context().add_class('btn-sm')
        hdr.pack_end(clear_btn, False, False, 0)
        card.pack_start(hdr, False, False, 0)

        hint = Gtk.Label(label='아래 칸을 클릭한 뒤 타이핑하세요. 한글 입력도 테스트할 수 있습니다.', xalign=0)
        hint.get_style_context().add_class('sub-label')
        card.pack_start(hint, False, False, 0)

        # 입력 영역
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sw.set_min_content_height(72)
        sw.set_max_content_height(72)

        self._kbd_buf = Gtk.TextBuffer()
        tv = Gtk.TextView(buffer=self._kbd_buf)
        tv.get_style_context().add_class('kbd-area')
        tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        tv.set_left_margin(8); tv.set_right_margin(8)
        tv.set_top_margin(6);  tv.set_bottom_margin(6)
        sw.add(tv)
        card.pack_start(sw, False, False, 0)

        clear_btn.connect('clicked', lambda _: self._kbd_buf.set_text(''))

        return card

    # ══════════════════════════════════════════════════════════════════
    # USB 카드
    # ══════════════════════════════════════════════════════════════════

    def _build_usb_card(self):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.get_style_context().add_class('card')

        title = Gtk.Label(label='USB 장치', xalign=0)
        title.get_style_context().add_class('section-title')
        card.pack_start(title, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.set_min_content_height(140)
        sw.set_max_content_height(300)
        self._usb_listbox = Gtk.ListBox()
        self._usb_listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        sw.add(self._usb_listbox)
        card.pack_start(sw, True, True, 0)

        self._ktb_label = Gtk.Label(xalign=0)
        self._ktb_label.get_style_context().add_class('status-dim')
        card.pack_start(self._ktb_label, False, False, 0)

        btn_row = Gtk.Box(spacing=6, halign=Gtk.Align.END)
        card.pack_start(btn_row, False, False, 0)

        refresh_btn = Gtk.Button(label='새로고침')
        refresh_btn.get_style_context().add_class('btn-ghost')
        refresh_btn.connect('clicked', lambda _: self._scan_usb())
        btn_row.pack_end(refresh_btn, False, False, 0)

        self._ktb_restart_btn = Gtk.Button(label='트랙볼 데몬 재시작')
        self._ktb_restart_btn.get_style_context().add_class('btn-danger')
        self._ktb_restart_btn.connect('clicked', self._on_restart_ktb)
        btn_row.pack_end(self._ktb_restart_btn, False, False, 0)

        self._retrigger_btn = Gtk.Button(label='USB 재인식')
        self._retrigger_btn.get_style_context().add_class('btn-warn')
        self._retrigger_btn.connect('clicked', self._on_retrigger_all)
        btn_row.pack_end(self._retrigger_btn, False, False, 0)

        self._xhci_btn = Gtk.Button(label='xHCI 컨트롤러 리셋')
        self._xhci_btn.get_style_context().add_class('btn-danger')
        self._xhci_btn.connect('clicked', self._on_xhci_reset)
        btn_row.pack_end(self._xhci_btn, False, False, 0)

        return card

    def _scan_usb(self):
        for child in self._usb_listbox.get_children():
            self._usb_listbox.remove(child)

        devices = get_usb_devices()
        failed = get_failed_ports()

        # 열거 실패 포트 먼저 표시
        for port in failed:
            self._usb_listbox.add(self._make_error_row(port))

        if devices:
            for dev in devices:
                self._usb_listbox.add(self._make_usb_row(dev))
        elif not failed:
            row = Gtk.ListBoxRow()
            row.add(Gtk.Label(label='USB 장치 없음', xalign=0))
            self._usb_listbox.add(row)

        self._usb_listbox.show_all()
        self._refresh_ktb_status()

    def _make_error_row(self, port):
        row = Gtk.ListBoxRow()
        row.get_style_context().add_class('err-row')
        hbox = Gtk.Box(spacing=8, margin_start=6, margin_end=6,
                       margin_top=4, margin_bottom=4)
        row.add(hbox)
        hbox.pack_start(Gtk.Label(label='⚠'), False, False, 0)
        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        name_lbl = Gtk.Label(label=f'포트 {port} — 열거 실패', xalign=0)
        name_lbl.get_style_context().add_class('err-label')
        info.pack_start(name_lbl, False, False, 0)
        sub = Gtk.Label(label='케이블/포트 점검 필요. xHCI 리셋을 시도하거나 직접 재삽입하세요.', xalign=0)
        sub.get_style_context().add_class('sub-label')
        info.pack_start(sub, False, False, 0)
        hbox.pack_start(info, True, True, 0)
        return row

    def _make_usb_row(self, dev):
        row = Gtk.ListBoxRow()
        if dev['highlight']:
            row.get_style_context().add_class('hl-row')

        hbox = Gtk.Box(spacing=8, margin_start=6, margin_end=6,
                       margin_top=4, margin_bottom=4)
        row.add(hbox)

        icon = ('🖱' if 'Kensington' in dev['highlight']
                else '⌨' if 'Realforce' in dev['highlight'] or 'Topre' in dev['highlight']
                else '🔌')
        hbox.pack_start(Gtk.Label(label=icon), False, False, 0)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        name_lbl = Gtk.Label(label=dev['display'], xalign=0)
        if dev['highlight']:
            name_lbl.get_style_context().add_class('hl-label')
        info.pack_start(name_lbl, False, False, 0)
        sub = Gtk.Label(
            label=f"{dev['name']}  {dev['vid']}:{dev['pid']}"
                  + (f"  {dev['speed']} Mbps" if dev['speed'] else ''),
            xalign=0)
        sub.get_style_context().add_class('sub-label')
        info.pack_start(sub, False, False, 0)
        hbox.pack_start(info, True, True, 0)

        btn = Gtk.Button(label='재인식')
        btn.get_style_context().add_class('btn-ghost')
        btn.get_style_context().add_class('btn-sm')
        sysfs = dev['sysfs']
        btn.connect('clicked', lambda _, p=sysfs, b=btn: self._on_retrigger_device(p, b))
        hbox.pack_end(btn, False, False, 0)
        return row

    def _refresh_ktb_status(self):
        active, pid = ktrackball_status()
        pid_txt = f' (PID {pid})' if pid else ''
        txt = f'ktrackball: {"✅ 실행 중" + pid_txt if active else "❌ 중지됨"}'
        self._ktb_label.set_text(txt)
        _sc(self._ktb_label, 'ok' if active else 'err')

    def _on_retrigger_device(self, sysfs_path, btn):
        btn.set_sensitive(False); btn.set_label('…')

        def worker():
            ok = retrigger_device(sysfs_path)
            GLib.idle_add(self._on_device_done, ok, btn)

        threading.Thread(target=worker, daemon=True).start()

    def _on_device_done(self, ok, btn):
        btn.set_sensitive(True); btn.set_label('재인식')
        GLib.timeout_add(1000, self._scan_usb)

    def _on_retrigger_all(self, btn):
        btn.set_sensitive(False); btn.set_label('재인식 중…')

        def worker():
            ok = retrigger_all()
            GLib.idle_add(self._on_retrigger_all_done, ok, btn)

        threading.Thread(target=worker, daemon=True).start()

    def _on_retrigger_all_done(self, ok, btn):
        btn.set_sensitive(True); btn.set_label('USB 재인식')
        GLib.timeout_add(1000, self._scan_usb)

    def _on_xhci_reset(self, btn):
        # 경고 다이얼로그
        d = Gtk.MessageDialog(
            transient_for=self, modal=True,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.OK_CANCEL,
            text='xHCI 컨트롤러 리셋')
        d.format_secondary_text(
            'USB 컨트롤러를 완전히 재초기화합니다.\n'
            '모든 USB 장치(트랙볼, 허브 등)가 2-3초간 연결이 끊겼다가 '
            '자동으로 재연결됩니다.\n\n'
            '계속하시겠습니까?')
        resp = d.run(); d.destroy()
        if resp != Gtk.ResponseType.OK:
            return

        btn.set_sensitive(False); btn.set_label('리셋 중… (2~3초)')

        def worker():
            ok = xhci_reset()
            GLib.idle_add(self._on_xhci_done, ok, btn)

        threading.Thread(target=worker, daemon=True).start()

    def _on_xhci_done(self, ok, btn):
        btn.set_sensitive(True); btn.set_label('xHCI 컨트롤러 리셋')
        GLib.timeout_add(2000, self._scan_usb)

    def _on_restart_ktb(self, btn):
        btn.set_sensitive(False); btn.set_label('재시작 중…')

        def worker():
            ok = restart_ktrackball()
            GLib.idle_add(self._on_ktb_done, ok, btn)

        threading.Thread(target=worker, daemon=True).start()

    def _on_ktb_done(self, ok, btn):
        btn.set_sensitive(True); btn.set_label('트랙볼 데몬 재시작')
        self._refresh_ktb_status()

    def _auto_refresh(self):
        self._refresh_ime_status()
        self._scan_usb()
        return True


if __name__ == '__main__':
    app = App()
    Gtk.main()
