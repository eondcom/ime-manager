# IME & USB 장치 관리자

Pop!\_OS / Ubuntu 계열 + IBus/Fcitx5/Kime 환경을 위한 GTK3 GUI 관리 도구입니다.

한글 입력기(IME) 전환과 USB 장치 재인식을 한 곳에서 처리합니다.

![screenshot placeholder](docs/screenshot.png)

---

## 문서

- [한글 IME 설정 가이드](docs/korean-ime-setup.md) — ibus-hangul 설치·설정, 한/영 키, IntelliJ, 앱별 동작
- [노트북 뚜껑 닫기 절전 안 될 때](docs/lid-suspend-fix.md) — AC 연결 시 HandleLidSwitchExternalPower 미설정 문제 해결

---

## 기능

### 한글 입력기 (IME)
- **ibus / fcitx5 / kime** 설치 여부 자동 감지
- 미설치 시 한 번에 설치 (`apt-get`, pkexec 인증)
- `/etc/environment` IM 환경변수 일괄 업데이트
- 기존 IME 데몬 종료 → 새 IME 데몬 즉시 시작

### 키보드 테스트
- 앱 안에서 바로 타이핑 테스트 (한글 포함)
- USB 키보드 연결 직후 입력 확인용

### USB 장치 관리
- `/sys/bus/usb/devices/` 전체 스캔 → 포트별 장치 목록
- **Kensington 트랙볼 · Realforce 키보드** 자동 강조 표시
- **열거 실패 포트** 감지 및 빨간 경고 표시
- 장치별 개별 재인식 (`udevadm trigger`)
- **xHCI 컨트롤러 리셋**: USB 컨트롤러 언바인드/재바인드로 완전 재초기화
- ktrackball 데몬 상태 표시 및 재시작

---

## 요구사항

```
python3
python3-gi          # PyGObject / GTK3 바인딩
gir1.2-gtk-3.0
policykit-1         # pkexec (권한 획득)
```

Ubuntu / Pop!\_OS:
```bash
sudo apt install python3-gi gir1.2-gtk-3.0 policykit-1
```

---

## 설치 및 실행

```bash
git clone https://github.com/eondcom/ime-manager.git
cd ime-manager
python3 ime-manager.py
```

앱 메뉴에 등록:
```bash
cp ime-manager.desktop ~/.local/share/applications/
update-desktop-database ~/.local/share/applications/
```

---

## 대상 환경

| 항목 | 내용 |
|------|------|
| OS | Ubuntu 24.04 / Pop!\_OS 22.04 이상 |
| 데스크탑 | GNOME, COSMIC, KDE (GTK3 필요) |
| 디스플레이 | X11 / Wayland 모두 동작 |
| 아키텍처 | x86\_64 |

---

## 주의사항

- **xHCI 컨트롤러 리셋**은 모든 USB 장치가 2–3초간 일시 해제됩니다.
- IME 적용은 `/etc/environment` 수정으로 **로그아웃/재시작 후 완전히 반영**됩니다.
- kime는 공식 apt 저장소가 없습니다. [GitHub Releases](https://github.com/Riey/kime/releases)에서 `.deb`를 내려받아 설치하세요.

---

## 라이선스

MIT
