# 노트북 뚜껑 닫기 절전 안 되는 문제 (Pop!_OS / systemd)

## 증상

- 배터리 상태에서는 뚜껑을 닫으면 절전(suspend)됨
- **AC 전원 연결(충전) 중**에는 뚜껑을 닫아도 절전되지 않음

## 원인

systemd-logind의 `HandleLidSwitchExternalPower` 값이 미설정(`""`)이다.

```bash
busctl get-property org.freedesktop.login1 /org/freedesktop/login1 \
  org.freedesktop.login1.Manager HandleLidSwitchExternalPower
# → s ""  ← 빈 값 = AC 연결 시 동작 정의 없음
```

logind는 뚜껑 닫기 이벤트 처리 시 전원 상태별로 다른 설정값을 참조한다.

| 상태 | 참조 설정 키 | 기본값 |
|------|-------------|--------|
| 배터리 | `HandleLidSwitch` | `suspend` |
| AC 전원 연결 | `HandleLidSwitchExternalPower` | **미설정(`""`)**  |
| 도킹 스테이션 / 외부 모니터 | `HandleLidSwitchDocked` | `ignore` |

`/etc/systemd/logind.conf`의 `HandleLidSwitchExternalPower=suspend`는 주석 처리되어 있으며, COSMIC 데스크탑도 이 값을 별도로 설정하지 않는다.

### 진단 명령어

```bash
# 현재 전원 상태 확인
busctl get-property org.freedesktop.login1 /org/freedesktop/login1 \
  org.freedesktop.login1.Manager OnExternalPower   # true = AC 연결

# 도킹 상태 확인
busctl get-property org.freedesktop.login1 /org/freedesktop/login1 \
  org.freedesktop.login1.Manager Docked

# 세 가지 HandleLidSwitch 현재 값 확인
busctl get-property org.freedesktop.login1 /org/freedesktop/login1 \
  org.freedesktop.login1.Manager HandleLidSwitch
busctl get-property org.freedesktop.login1 /org/freedesktop/login1 \
  org.freedesktop.login1.Manager HandleLidSwitchExternalPower
busctl get-property org.freedesktop.login1 /org/freedesktop/login1 \
  org.freedesktop.login1.Manager HandleLidSwitchDocked

# inhibitor 목록 (절전 막는 프로세스 확인)
systemd-inhibit --list
```

## 해결

`/etc/systemd/logind.conf.d/` 에 오버라이드 파일을 생성해 세 가지 값을 명시한다.

```bash
sudo mkdir -p /etc/systemd/logind.conf.d

sudo tee /etc/systemd/logind.conf.d/lid-suspend.conf << 'EOF'
[Login]
HandleLidSwitch=suspend
HandleLidSwitchExternalPower=suspend
HandleLidSwitchDocked=ignore
EOF

sudo systemctl restart systemd-logind
```

재시작 없이 즉시 적용된다.

### 적용 확인

```bash
busctl get-property org.freedesktop.login1 /org/freedesktop/login1 \
  org.freedesktop.login1.Manager HandleLidSwitchExternalPower
# → s "suspend"  ← 정상
```

## 설정값 의미

| 값 | 동작 |
|----|------|
| `suspend` | 절전 (RAM 유지, 빠른 복귀) |
| `hibernate` | 최대 절전 (디스크 저장, 전원 완전 차단) |
| `hybrid-sleep` | suspend + hibernate 병행 |
| `lock` | 화면 잠금만 (절전 안 함) |
| `ignore` | 아무것도 안 함 |
| `poweroff` | 전원 끄기 |

## 참고

- 외부 모니터가 연결된 상태(`Docked=true`)에서는 `HandleLidSwitchDocked=ignore`가 적용되어 뚜껑을 닫아도 절전되지 않는다. 이는 의도된 동작이다 (클램쉘 모드).
- COSMIC 데스크탑은 `handle-lid-switch` inhibitor를 등록하지 않으므로 logind가 직접 처리한다.
- 이 설정은 `/etc/systemd/logind.conf` 직접 수정 대신 `logind.conf.d/` 오버라이드를 사용하므로 패키지 업데이트 시에도 유지된다.
