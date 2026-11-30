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

## 사용하는 외부 자료

### 데이터 (실행할 때 인터넷에서 받음, 저장소에는 넣지 않음)
- **tarkov.dev** (The Hideout) — 총·부품·상인 데이터 `https://json.tarkov.dev`, 아이템 사진 `https://assets.tarkov.dev`
  - https://tarkov.dev · https://github.com/the-hideout

### 프로그램이 쓰는 라이브러리
| 이름 | 쓰는 곳 | 라이선스 |
|---|---|---|
| Flask | 프로그램 서버 | BSD-3-Clause |
| Requests | 데이터 받기 | Apache-2.0 |
| pywebview | 프로그램 창 | BSD-3-Clause |

## 게임과의 관계 (안전)
- ModBench 는 tarkov.dev 공개 데이터만 씁니다. 게임은 전혀 건드리지 않습니다.
- 게임 **메모리 읽기, 게임 파일 수정·꺼내기, 모드, 화면 위에 그리기(오버레이)는 하지 않습니다.**
