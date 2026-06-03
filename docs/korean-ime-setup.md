# 한글 IME 설정 (Pop!_OS / COSMIC / Wayland)

## 환경

- Dell XPS 15 9570 (한국어 키보드 — 한/영·한자 물리 키 있음, layout `kr`)
- Pop!_OS 24.04, COSMIC 데스크탑, Wayland
- IME: **ibus-hangul**

## 결론 먼저

세 가지 독립적인 원인이 모두 겹쳐 있었다. 모두 수정해야 동작한다.

1. **IME 스택 통일** — `/etc/environment` 값이 fcitx로 덮어써진 상태였음 → ibus로 전환
2. **한/영 키 인식** — COSMIC xkb 설정에서 RAlt가 AltGr로 하이재킹되어 한/영 키심이 전달 안 됨 → xkb 옵션 수정
3. **IntelliJ 네이티브 Wayland** — JBR 25가 WLToolkit 기본값으로 XIM을 무시 → XToolkit 강제

---

## 1. IME 스택 통일 (ibus)

### 설치

```bash
sudo apt install ibus ibus-hangul
```

### /etc/environment 설정

```bash
sudo tee /etc/environment << 'EOF'
GTK_IM_MODULE=ibus
QT_IM_MODULE=ibus
XMODIFIERS=@im=ibus
INPUT_METHOD=ibus
SDL_IM_MODULE=ibus
GLFW_IM_MODULE=ibus
EOF
```

### 자동 시작 (systemd user service)

`~/.config/systemd/user/ibus.service`:

```ini
[Unit]
Description=IBus Input Method Daemon
PartOf=graphical-session.target
After=graphical-session.target

[Service]
ExecStart=/usr/bin/ibus-daemon --replace --xim
Restart=on-failure
RestartSec=3

[Install]
WantedBy=graphical-session.target
```

```bash
systemctl --user enable --now ibus.service
```

기존 `~/.config/autostart/ibus.desktop`은 비활성화 (`Hidden=true`)하여 중복 실행 방지.

> **중요**: `-d` (daemonize) 플래그 사용 금지. 부모 프로세스가 즉시 종료되어 systemd가 서비스를 "완료됨"으로 처리하고 재시작하지 않음.

### ibus-hangul 설정

```bash
gsettings set org.gnome.desktop.input-sources sources "[('ibus', 'hangul')]"
# 또는
ibus-setup  # GUI 설정
```

**반드시 로그아웃 → 재로그인** 후 환경변수가 적용된다.

---

## 2. 한/영 키 설정 (COSMIC xkb)

COSMIC compositor가 `lv3:ralt_switch` 옵션으로 RAlt 위치를 AltGr로 사용해 한/영 키심(Hangul keysym)을 막고 있었음.

`~/.config/cosmic/com.system76.CosmicComp/v1/xkb_config` 수정:

```
options: "korean:ralt_hangul,korean:rctrl_hanja"
```

- 오른쪽 Alt(한/영 키) → Hangul 토글
- 오른쪽 Ctrl → 한자 변환
- Super+Space / Shift+Space도 토글 가능

---

## 3. IntelliJ 한글 입력 (JBR 25)

IntelliJ 2026.1 (JBR 25)는 네이티브 Wayland(WLToolkit)가 기본값이라 `XMODIFIERS`를 무시한다.

`idea64.vmoptions`에 추가:

```
-Dawt.toolkit.name=XToolkit
-Drecreate.x11.input.method=true
```

IntelliJ 완전 재시작 후 적용. 에디터 한글 입력 동작.

---

## 앱별 동작 현황

| 앱 | 입력 경로 | 한글 동작 |
|----|----------|-----------|
| gnome-terminal | text-input-v3 (Wayland) | ✅ 정상 |
| COSMIC terminal (cosmic-term) | libcosmic/iced | ❌ 불가 (upstream 미지원) |
| Firefox 151 | Wayland native | ⚠ threads.com에서 첫 글자 버그 |
| IntelliJ 2026.1 | XWayland (XToolkit 강제) | ✅ 정상 |
| 기타 GTK 앱 | text-input-v3 | ✅ 정상 |

### Firefox threads.com 버그 우회

threads.com에서 한글 입력 시 첫 글자가 단축키로 처리되는 문제:

```bash
# XWayland 모드로 실행 (XIM 경로 사용)
MOZ_ENABLE_WAYLAND=0 firefox

# 또는 about:config 에서
widget.wayland.text-input-v3.enabled = false
```

---

## 진단 명령어

```bash
# 현재 실행 중인 IME 데몬
pgrep -a ibus-daemon
pgrep -a fcitx5
pgrep -a kime

# /etc/environment 확인
grep IM_MODULE /etc/environment

# ibus 상태
ibus version
ibus list-engine | grep hangul

# 입력 장치 목록
cat /proc/bus/input/devices | grep -A5 keyboard

# logind가 인식 중인 입력 장치
journalctl -u systemd-logind | grep "Watching system buttons"
```

---

## 관련 도구

→ [IME & USB 장치 관리자 GUI](../ime-manager.py): ibus/fcitx5/kime 전환, 설치, 데몬 재시작을 GUI로 처리
