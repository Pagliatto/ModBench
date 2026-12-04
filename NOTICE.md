# NOTICE — 출처와 라이선스

ModBench는 **Escape from Tarkov 비공식 팬 도구**입니다.
**Battlestate Games(BSG)와 관련이 없으며, BSG가 만들거나 승인한 프로그램이 아닙니다.**
"Escape from Tarkov", 게임 속 이름·아이템 그림 등은 Battlestate Games Limited 의 자산입니다.

ModBench is an **unofficial fan-made tool** for Escape from Tarkov.
It is **not affiliated with or endorsed by Battlestate Games**. Game names, terms and item images
belong to Battlestate Games Limited.

## 이 프로젝트의 라이선스

| 대상 | 라이선스 |
|---|---|
| 소스 코드 (`app/`, `tools/`, 배치 파일) | **MIT** — `LICENSE` 참고 |
| 게임 로그 읽기 (`app/quest_log.py`, `app/log_tail.py`) | **MIT** — RaidBriefer(같은 작성자)에서 가져옴 |
| 위키 보정 (`data/corrections.json`) | **CC BY-NC-SA 3.0** — 공식 위키에서 확인한 사실(인레이드에서 구하는 곳 등), 항목마다 출처 링크와 확인 날짜 |
| 로고·아이콘 (`docs/logo/`, `app/static/icons/`) | MIT (이 프로젝트에서 만든 것) |
| 퀴니 캐릭터 그림 (`docs/quinni/`, 프로그램 안 `app/static/quinni/`) | **MIT 아님** — 저작권 QuinniLab. AI 도구(Illustrious-XL + 자체 LoRA)로 그림. 다른 곳에 쓰려면 허락 필요 |

## 사용하는 외부 자료

### 데이터 (실행할 때 인터넷에서 받음, 저장소에는 넣지 않음)
- **tarkov.dev** (The Hideout) — 총·부품·상인·교환·제작·퀘스트 보상 데이터 `https://json.tarkov.dev`, 아이템 사진 `https://assets.tarkov.dev`
  - https://tarkov.dev · https://github.com/the-hideout

### 위키 보정의 출처
- **Escape from Tarkov Wiki (Fandom)** — https://escapefromtarkov.fandom.com (라이선스 CC BY-NC-SA)
  - `data/corrections.json` 은 총 페이지의 Location(인레이드에서 구하는 곳) 등 tarkov.dev 에 없는 사실을 확인해 적은 것으로, 같은 조건 **CC BY-NC-SA 3.0** 으로 배포합니다. 그래서 ModBench 를 유료로 팔거나 광고를 붙여 배포하면 안 됩니다.

### 프로그램이 쓰는 라이브러리
| 이름 | 쓰는 곳 | 라이선스 |
|---|---|---|
| Flask | 프로그램 서버 | BSD-3-Clause |
| Requests | 데이터 받기 | Apache-2.0 |
| pywebview | 프로그램 창 | BSD-3-Clause |

## 게임과의 관계 (안전)
- ModBench 는 tarkov.dev 공개 데이터와, 끝낸 퀘스트를 알기 위해 게임이 남기는 **로그 파일을 읽기만** 합니다 (RaidBriefer 와 같은 방식).
- 게임 **메모리 읽기, 게임 파일 수정·꺼내기, 모드, 화면 위에 그리기(오버레이)는 하지 않습니다.**
