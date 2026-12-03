<p align="center">
  <a href="README.md">English</a> · <b>한국어</b>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo/ModBench-horizontal.png">
    <img src="docs/logo/ModBench-horizontal-light.png" alt="ModBench" width="560">
  </picture>
</p>

<p align="center">
  <b>부품을 사기 전에 먼저 끼워 보고, 지금 살 수 있는지까지 한 화면에.</b><br>
  Escape from Tarkov 비공식 총기 모딩 미리 보기 프로그램 (Windows) — PvE · PvP · 시즌
</p>

<p align="center">
  <img src="docs/quinni/quinni-avatar.png" alt="퀴니" width="40" align="absmiddle">
  <i>"안녕, 난 퀴니! 사기 전에 먼저 끼워 보자. 루블은 소중하니까! ✨"</i>
</p>

<p align="center">
  <a href="https://github.com/QuinniLab/ModBench/releases/latest"><b>⬇ 최신 버전 받기 (Windows)</b></a>
  &nbsp;·&nbsp; <a href="#설치">설치 방법</a>
  &nbsp;·&nbsp; <a href="https://discord.gg/8MYr8QABYU">💬 디스코드</a>
</p>

<p align="center">
  <a href="https://github.com/QuinniLab/ModBench/releases/latest"><img src="https://img.shields.io/github/v/release/QuinniLab/ModBench?label=version&color=72E4D3" alt="최신 버전"></a>
  <a href="https://github.com/QuinniLab/ModBench/releases"><img src="https://img.shields.io/github/downloads/QuinniLab/ModBench/total?color=72E4D3" alt="다운로드 수"></a>
  <a href="https://discord.gg/8MYr8QABYU"><img src="https://img.shields.io/badge/Discord-join-72E4D3?logo=discord&logoColor=white" alt="디스코드"></a>
</p>

> ModBench 는 **비공식** 팬 도구입니다. Battlestate Games(BSG)와 관련이 없고, BSG 가 승인한 프로그램이 아닙니다.

<p align="center">
  <img src="docs/screenshots/ko/build.png" alt="조립 화면: 왼쪽에 총 사진과 수치, 가운데 부품 자리 나무, 오른쪽에 고른 자리의 부품 목록" width="860">
</p>

| 홈 | 조건 맞춤 추천 |
|:---:|:---:|
| <img src="docs/screenshots/ko/home.png" width="420"> | <img src="docs/screenshots/ko/recommend.png" width="420"> |

## 🔧 하는 일

<img src="docs/quinni/quinni-rifle.png" alt="소총을 든 퀴니" width="110" align="right">

- **부품 자리마다 부품을 끼워 보면** 에르고·반동·무게가 바로 바뀌어요.
- **지금 살 수 있나요?** 부품마다 상인과 레벨, 플리마켓, 교환, 퀘스트로 풀림을 보여 주고, 가장 싼 값과 조립 합계도 보여 줘요.
- **조건 맞춤 추천**: 에르고 최소·반동 최대를 정하면, 지금 살 수 있는 부품으로 가장 싼 조립·반동이 가장 낮은 조립·에르고가 가장 높은 조립을 찾아 줘요.
- **조립 저장과 공유**: 짧은 코드로 친구와 공유
- **한국어와 영어**, 아이템 이름은 게임에 나오는 그대로, 업데이트는 버튼 한 번.

<details>
<summary><b>기능 전체 보기</b></summary>

**조립 화면**
- 총 사진, 선으로 이어진 부품 자리 나무, 기본 조립과 비교한 수치 막대
- 같이 못 쓰는 부품은 이유와 함께 흐리게, 꼭 끼워야 하는 자리는 표시
- 부품에 마우스를 올리면 큰 사진, 즐겨찾기한 부품은 맨 위
- 자리를 잠그면 추천이 그 부품을 그대로 둠

**구하기**
- 캐릭터 레벨과 상인 레벨로 지금 살 수 있는지 판단, 끝낸 퀘스트는 게임 로그에서 읽음 (읽기만)
- 지금 가장 싼 값 (상인 가격 또는 플리마켓 24시간 평균). 켜 둔 동안 한 시간마다 새로 받음
- 다른 방법: 교환·제작·퀘스트 보상·인레이드

**조건 맞춤 추천**
- 에르고 최소·수직 반동 최대 막대, 예산(선택), 지금 살 수 있는 부품만
- 탄창은 지금 끼운 그대로 둠

**더 보기**
- 게임 모드: PvE · PvP · 시즌, 모드마다 레벨과 플리마켓 가격이 따로
- 🔔 알림함: 문제가 생기면 코드로 보여 주고, 신고 버튼이 코드를 채워 줌

**알아 두면 좋은 것**
- **풀 HD 화면**(1920×1080)에 맞춰 만들었어요. 창을 줄이면 칸 수가 줄고, 화면 절반(960, Win + ←)에서도 쓸 수 있어요.
- 가격과 구할 수 있는지는 tarkov.dev 데이터라 게임보다 조금 늦을 수 있어요.
</details>

## 안전한가요?

ModBench 가 쓰는 것은 이것뿐이에요:

- [tarkov.dev](https://tarkov.dev) **공개 데이터** (총·부품·상인·가격)와 공식 위키로 확인한 몇 가지 사실. 업데이트 확인은 이 저장소에 최신 버전 번호만 물어봐요
- 끝낸 퀘스트를 알기 위한 게임 **로그 파일** (읽기만)

**게임 메모리 읽기, 게임 파일 수정·꺼내기, 모드, 화면 위에 그리기(오버레이)는 하지 않아요.** 레이드에 들어가기 전에 따로 창을 띄워 쓰는 프로그램이에요.

## 설치

1. **[최신 배포](https://github.com/QuinniLab/ModBench/releases/latest)** 에서 **`ModBench-vX.Y.Z-windows.zip`** 을 받아요.
2. 원하는 곳에 **압축을 풀어요**. 압축 파일 안에서 바로 실행하면 조립이 저장되지 않아요.
3. 폴더 안의 **`ModBench.exe`** 를 실행해요.

> **"Windows의 PC 보호" 창이 뜨면** **추가 정보 → 실행** 을 눌러 주세요. 개인이 만든 무료 프로그램이라 유료 코드 서명 인증서가 없어서 뜨는 창이에요.

- **필요한 것**: Windows 10/11, 인터넷. 게임이 없어도 되지만, 그러면 끝낸 퀘스트는 읽을 수 없어요
- **기록**(설정·조립)은 폴더 안 `user_data` 에 저장돼요. **지우려면** 폴더째 지우면 돼요.
- **소스로 실행**: Python 3.12 이상, `install.bat` → `run.bat`

## 버그와 질문

- 💬 **[디스코드](https://discord.gg/8MYr8QABYU)**: 질문, 작은 문제 &nbsp;·&nbsp; 🐞 **[깃허브 Issues](../../issues)**: 버그 신고, 기능 제안
- 문제가 생기면 **`report.txt`** 를 같이 올려 주세요: 오른쪽 위 🔔 → **[기록 파일 위치 열기]**. 시각·버전·오류 코드만 들어 있어서 그대로 올려도 돼요.
- ⚠ **게임 로그 파일과 `error_detail.log` 는 올리지 마세요.** 개인 정보가 들어 있을 수 있어요.

## 라이선스와 출처

- 소스 코드: **MIT** ([LICENSE](LICENSE)).
- 같이 들어 있는 보정 데이터(공식 위키 기반)는 **비영리** (CC BY-NC-SA) 라서, ModBench 는 **무료·비영리로만** 배포할 수 있어요.
- 출처와 라이선스 전체는 [NOTICE.md](NOTICE.md) 에 있어요.

"Escape from Tarkov", 게임 속 이름과 아이템 그림은 Battlestate Games Limited 의 자산이에요.

---

<p align="center">
  <img src="docs/quinni/quinni-wave.png" alt="손을 흔드는 퀴니" width="120"><br>
  <i>"멋진 총 완성하면 디스코드에서 자랑해 줘! 👋"</i><br>
  <sub>퀴니는 QuinniLab의 오리지널 캐릭터이고, AI 도구로 그렸어요. 캐릭터 그림은 MIT 라이선스에 포함되지 않아요.</sub>
</p>
