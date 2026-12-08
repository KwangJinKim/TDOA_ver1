# TDOA_ver1 — 진동 센서 채널 벤치 코드

IEPE 가속도 센서(PCB 352C33) 4채널과 type3 AFE 보드로 **충격 도착 시간차(TDOA)** 를 측정하기 위한 벤치 스크립트입니다.
측정은 Tektronix MSO64로 하고, 보드 점검에는 GW Instek AFG-2005를 씁니다.
임팩트 해머(Dytran 60210A20)는 AFE 보드를 거쳐 GW Instek GDS-2072A CH1에 연결하고, MSO64 AUX OUT으로 GDS를 외부 트리거해 두 스코프의 시간을 맞춥니다(지연 100 ns 보정).

## 신호 경로 (채널 1개)

```
센서 ─ J1 ─ C4 ─ ½ 분압(R14 탭) ─ U5 LMV751 ×2.35 ─ U1 THS4551 MFB ×2 ─ U6 OPA320 차동→단일 ─ J2 ─ MSO64 CHn
                                  VCOM 2.5 V, 5 V 전원, IEPE용 24 V 부스트
```

- 감도 **0.231 V/g** (센서 100 mV/g × 보드 이득 2.31). J2 DC는 약 2.43–2.50 V입니다.
- 출력 한계는 약 0 V와 4.82 V로, **+10.5 g / −10.7 g** 에 해당합니다.

## 구성

모든 파일은 이 폴더(`sensor_channel/`) 하나에 있습니다.

| 파일 | 내용 |
|---|---|
| `instruments.py` | MSO64(pyvisa), AFG(시리얼), GDS-2072A(시리얼, 슬레이브 설정과 파형 읽기) 공통 함수: 단일 취득, 파형 읽기, 채널 설정 저장·복원, 사인 피팅. 감도와 채널 색 같은 공통 상수도 여기에 있습니다 |
| `afe_gain.py` | 보드 한 장의 1 kHz 이득 측정 (AFG → J1, J2 → CHn), 20/200/1000 mVpp |
| `afe_limit.py` | AFG 진폭을 단계적으로 올려 보드 출력이 어디서 잘리는지 확인 (예상 대비 부족분, g 환산) |
| `find_tone.py` | AFG 톤이 어느 채널에 나오는지 확인 (케이블·연결 점검) |
| `node_probe.py` | 보드 내부 노드(R14, U5 출력, U6 +IN …)를 CH4 프로브로 찍어 J2와 비교 |
| `sensor_noise.py` | 센서 연결 상태의 4채널 DC, 노이즈 rms, 스펙트럼 피크, 채널 간 상관 |
| `impact_capture.py` | **충격 대기**: 신호가 오면 정지하고 4채널 저장 (npz/json/png) |
| `tdoa.py` | **충격 분석**: 채널 요약(노이즈, 최대·최소, 잘림), 임계값별 도착 시점, 상호상관 지연, 도착 확대 그래프, 채널별 그래프. 해머 데이터가 있으면 접촉 시점, 채널별 접촉 후 도착 시간, 해머 기준 그래프(`_hammer.png`) |
| `scope_util.py` | 스코프 보조 기능: idn / clear / probes / stack / overlay / zoom / unzoom / run |
| `cam_live.py` | USB 카메라 실시간 창 (보드 점검용, 검은 화면이면 자동 재연결) |
| `bench_20261208.md` | 2026-12-08 측정 결과와 판단 |
| `requirements.txt` | 필요한 파이썬 패키지 |

## 사용법

```bash
cd sensor_channel
pip install -r requirements.txt

# 보드 점검
python afe_gain.py 4 0.02 0.2 1.0        # CH4 보드 이득
python find_tone.py                      # AFG 신호가 어느 채널에 있는지 확인
python node_probe.py R14 0.2             # R14 노드 프로빙

# 센서 연결 후
python sensor_noise.py                   # 조용한 상태의 노이즈
python impact_capture.py --trig 1        # 충격 대기 (최대 600 s), data/wait_HHMMSS.npz 저장
python impact_capture.py --trig 1 --tag hammer --gds   # 해머(GDS CH1)도 함께 저장

# 분석
python tdoa.py data/wait_150746.npz
python tdoa.py data/hammer_163913.npz   # 해머 기준 그래프 *_hammer.png 포함
```

`impact_capture.py`의 기본 트리거는 CH1, 양방향 에지, 기준선 + 0.2 V(약 0.87 g)입니다.
기록 구간은 −20 ~ +80 ms(10 ms/div)이고, HiRes 12.5 MS/s(샘플 간격 80 ns)로 받습니다.

## TDOA 분석 요령

- **도착 순서는 작은 임계값(0.2–1 g)으로 잡습니다.** 측정한 4번의 충격 모두에서 순서가 일관되게 나왔습니다.
- **상호상관은 첫 도착 파형이 비슷할 때만 씁니다**(상관 0.9 이상). 약 15 kHz로 울리는 파형에서는 한 주기(약 65 µs) 어긋난 곳을 잡을 수 있습니다.
- **모든 채널에 동시에 나타나는 성분은 빼야 합니다.** 전파되는 파가 아니므로, 섞이면 낮은 임계값 도착 시점이 틀어집니다.
- **첫 도착파(0 ~ 0.5 ms)만 씁니다.** 그 뒤의 펄스는 채널마다 시점이 제각각이라, 센서나 마운트가 덜그럭거리는 것으로 보입니다.
- 위치를 계산하려면 **보드 간 지연 보정**(AFG를 4개 보드에 동시 입력)과 **구조물 파동 속도 실측**(위치를 아는 곳 타격)이 필요합니다.

## 벤치 주의 사항

- AFG-2005는 `SOUR1:AMPL?`가 **설정값의 절반**을 돌려줍니다. 진폭을 복원할 때는 읽은 값에 2를 곱해야 합니다.
- MSO64를 USB 허브(특히 카메라와 같은 허브)에 물리면 연결이 자주 끊깁니다. **PC 본체 포트에 직접** 꽂거나 LAN으로 연결하세요.
  전송이 중간에 끊기면 `python scope_util.py clear`를 실행하세요. VISA 호출 자체가 멈추면 USB를 뽑았다 꽂아야 합니다.
- 실험이 끝나면 AFG 출력을 먼저 끄고, 그다음 전원을 끕니다.
