// 알림함 (RaidBriefer 알림함 방식): 위쪽 줄 종 버튼 + 문제 수 배지, 누르면 문제 목록과 신고 버튼
// 서버(app/alerts.py·report_log.py)는 코드만 보냄. 뜻·문장은 화면 사전 alerts.codes
// 신고 내용(내용 복사)은 설정 '정보·신고' 탭과 같이 씀: reportText()
// state·api·el 은 home.js 것을 씀

const REPORT_GITHUB = "https://github.com/QuinniLab/ModBench/issues/new/choose"; // 신고 양식 고르는 곳 (.github/ISSUE_TEMPLATE)
const REPORT_DISCORD = "https://discord.gg/8MYr8QABYU"; // RaidBriefer 와 같은 서버, ModBench 채널 (공개 초대 링크, 비밀 아님)

let alertsData = { codes: [], errors: [] };

async function pollAlerts() {
  try {
    alertsData = await api("/api/alerts");
  } catch (error) {
    return; // 서버가 잠깐 대답 못 해도 다음에 다시
  }
  renderAlertsButton();
  if (!$("alertsPop").hidden) renderAlertsList();
}

function alertCount() {
  return alertsData.codes.length + alertsData.errors.length;
}

function renderAlertsButton() {
  const count = alertCount();
  const badge = $("alertsBadge");
  badge.hidden = count === 0;
  badge.textContent = count > 9 ? "9+" : String(count);
  $("alertsBtn").classList.toggle("has", count > 0);
  const label = count ? t("alerts.countLabel", { count }) : t("alerts.title");
  $("alertsBtn").title = label;
  $("alertsBtn").setAttribute("aria-label", label);
}

function renderAlertsList() {
  const list = $("alertsList");
  const rows = [];
  for (const code of alertsData.codes) {
    const row = el("div", "al-item");
    row.append(el("span", "al-code", code), alertText("alerts.codes." + code));
    rows.push(row);
  }
  for (const error of alertsData.errors) {
    const row = el("div", "al-item err");
    const text = alertText("alerts.codes.ERR");
    text.append(el("span", "al-type", t("alerts.errorType", { type: error.type })));
    row.append(el("span", "al-code", error.code), text);
    rows.push(row);
  }
  // 문제 없음일 때만 엄지 척 퀴니 (문제가 있으면 그림 없이 경고에 집중)
  if (!rows.length) {
    const ok = el("p", "al-empty");
    const face = el("img", "q-thumbs");
    face.src = (window.QUINNI || {}).thumbs || "";
    face.alt = "";
    face.title = t("quinni.name");
    face.draggable = false;
    face.onerror = () => face.remove();
    ok.append(face, el("span", "", t("alerts.empty")));
    rows.push(ok);
  }
  list.replaceChildren(...rows);
  $("alertsAck").hidden = alertsData.errors.length === 0;
  $("alertsHelp").hidden = alertCount() === 0;
}

function alertText(key) {
  const box = el("div", "al-text");
  box.append(el("b", "", t(key + ".title")), el("span", "", t(key + ".body")));
  return box;
}

function toggleAlerts(open) {
  const pop = $("alertsPop");
  const show = open ?? pop.hidden;
  if (show) {
    hideRoutePop();
    renderAlertsList();
    $("alertsMsg").textContent = "";
  }
  pop.hidden = !show;
  $("alertsBtn").setAttribute("aria-expanded", String(show));
}

// 신고 내용: 버전·Windows·화면 언어·데이터 확인 시각·로그 상태·알림 코드·report.txt 최근 기록
// (안전한 내용만: 경로·사용자 이름·오류 원문 없음)
async function reportText() {
  const [info, about] = await Promise.all([api("/api/report-info"), api("/api/about")]);
  const codes = [...alertsData.codes, ...alertsData.errors.map((e) => `${e.code} (${e.type})`)];
  const when = about.dataChecked ? new Date(about.dataChecked * 1000).toISOString().slice(0, 16).replace("T", " ") + " UTC" : "-";
  return t("alerts.reportTemplate", {
    version: info.version, windows: info.windows || "-", lang: window.LANG, mode: about.mode, data: when, quests: about.quests,
    codes: codes.length ? codes.join(", ") : t("alerts.noCodes"), recent: info.recent,
  });
}

// [내용 복사]: 결과 문장을 msg 줄에 (알림함·설정 창이 같이 씀)
async function copyReport(msg, okClass, badClass) {
  try {
    await navigator.clipboard.writeText(await reportText());
    msg.textContent = t("alerts.copied");
    msg.className = okClass;
  } catch (error) {
    msg.textContent = t("alerts.copyFailed");
    msg.className = badClass;
  }
}

async function openReportFolder(msg, badClass) {
  try {
    const res = await api("/api/report/open-folder", {});
    if (res.ok) return;
  } catch (error) {
    // 아래 안내
  }
  msg.textContent = t("alerts.openFailed");
  msg.className = badClass;
}

// 바깥 링크 버튼: 프로그램 창에서는 target=_blank 링크가 기본 브라우저로 열림 (pywebview)
function linkButton(url, label, cls = "btn") {
  const link = el("a", cls, label);
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener";
  return link;
}

// ---------- 시작 ----------

{
  const actions = $("alertsActions");
  actions.prepend(linkButton(REPORT_DISCORD, t("alerts.discord"), "btn primary"), linkButton(REPORT_GITHUB, t("alerts.github")));
}
$("alertsBtn").onclick = (e) => { e.stopPropagation(); toggleAlerts(); };
$("alertsCopy").onclick = () => copyReport($("alertsMsg"), "al-msg ok", "al-msg bad");
$("alertsFile").onclick = () => openReportFolder($("alertsMsg"), "al-msg bad");
$("alertsAck").onclick = async () => {
  const upto = Math.max(0, ...alertsData.errors.map((e) => e.n));
  try {
    await api("/api/report/ack", { upto });
  } catch (error) {
    return;
  }
  await pollAlerts();
};
document.addEventListener("click", (e) => { if (!e.target.closest(".alerts")) toggleAlerts(false); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") toggleAlerts(false); });
pollAlerts();
setInterval(pollAlerts, 5000);
