/* ═══════════════════════════════════════════════════════════
   살롱킥 릴스 스튜디오 · app.js
   프론트엔드는 'spec' 하나만 만들어 엔진(1단계: PC 브릿지 /
   2단계: 웹 렌더러)에 넘깁니다. 엔진만 바꿔 끼우면 됩니다.
   ═══════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var sleep = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };

  var LS = {
    url: 'rs.bridge.url',
    token: 'rs.bridge.token',
    jobs: 'rs.jobs',
    engine: 'rs.engine',
    style: 'rs.style',
    script: 'rs.script',
    captions: 'rs.captions',
    seen: 'rs.seen',
    cutMs: 'rs.cutMs',
    template: 'rs.template',
    hook: 'rs.hook',
    split: 'rs.split',
    pace: 'rs.pace'
  };

  var CUT_MS = 1800;
  var HOOK_MS = 3500;
  var ZOOM_PCT = 108;
  var SPEED = 1.15;
  var MAX_CLIPS = 12;

  /* ── 레퍼런스 3종 템플릿 (제미나이 영상 분석 기반) ── */
  var TEMPLATES = {
    title_hook: { key: 'title_hook', name: '훅 타이틀+자막', desc: '2층 타이틀 · 중앙 자막' },
    kitsch_rec: { key: 'kitsch_rec', name: '키치 REC', desc: '캠코더 프레임 · 라벤더 자막' },
    split_compare: { key: 'split_compare', name: '2분할 비교', desc: '좌우 카드 · 하단 박스 자막' }
  };
  var HIGHLIGHTS = [
    { color: '#C4B5FD', name: '라벤더' },
    { color: '#FFA726', name: '오렌지' },
    { color: '#FFF176', name: '연노랑' }
  ];

  /* ── 자막 스타일 정의(화면 CSS와 PC 엔진이 같은 이름을 씀) ── */
  var STYLES = {
    ohora: {
      key: 'ohora', name: '오호라 톤', desc: '상단 여백 흰 산세리프',
      props: { position: 'top', font: 'sans', color: '#FFFFFF', weight: 520, stroke: false, badge: false, letterSpacing: '-0.02em' }
    },
    bold: {
      key: 'bold', name: '시선집중 볼드', desc: '굵은 화이트 + 블랙 외곽선',
      props: { position: 'bottom', font: 'sans', color: '#FFFFFF', weight: 900, stroke: true, strokeColor: '#08090C', badge: false, letterSpacing: '-0.045em' }
    },
    lavender: {
      key: 'lavender', name: '살롱킥 라벤더', desc: '라벤더 포인트 뱃지',
      props: { position: 'bottom', font: 'sans', color: '#FFFFFF', weight: 800, stroke: false, badge: true, badgeColor: '#7C5CFC', letterSpacing: '-0.02em' }
    }
  };

  var DEMO_SCRIPT = '속눈썹펌 3주 차. 아침 화장 시간이 5분에서 2분으로 줄었어요.';
  var DEMO_HOOK = { badge: '원장님 필독', title: '일주일 2시간에\n릴스 *10개*', color: '#FFA726' };
  var DEMO_CAPTIONS = [
    '속눈썹펌 3주 차',
    '아침 5분이 2분으로',
    '화장 없이 나가도 되는 눈',
    '이번 주 예약은 프로필 링크'
  ].join('\n');

  /* ── 시술 × 목적 1탭 프리셋 (대본 3줄 + 자막 컷) ── */
  var TREATMENTS = [
    { key: 'lash', name: '속눈썹펌' },
    { key: 'brow', name: '눈썹 반영구' },
    { key: 'lip', name: '입술 반영구' },
    { key: 'scalp', name: '두피타투' }
  ];
  var PURPOSES = [
    { key: 'before', name: '시술 전후' },
    { key: 'care', name: '유지력·관리' },
    { key: 'open', name: '예약 오픈' }
  ];
  var PRESETS = {
    'lash|before': {
      hook: { badge: '속눈썹펌', title: '아침 5분이\n*2분*으로', color: '#FFA726' },
      script: ['속눈썹펌 하고 화장 순서가 바뀌었어요.', '마스카라 없이도 눈이 떠 있어서 아침 5분이 2분으로 줄었습니다.', '이번 주 예약은 프로필 링크에서'],
      captions: ['속눈썹펌 3주 차', '마스카라 없이 눈이 떠 있어요', '아침 5분이 2분으로', '예약은 프로필 링크']
    },
    'lash|care': {
      hook: { badge: '유지력 꿀팁', title: '속눈썹펌\n*오래* 가는 법', color: '#C4B5FD' },
      script: ['속눈썹펌이 오래 가는 사람은 세안이 달라요.', '눈은 비비지 말고, 오일 클렌저 대신 워터 타입으로만 닦아 주세요.', '관리법이 궁금하면 DM 주세요'],
      captions: ['속눈썹펌 오래 가는 법', '눈은 비비지 않아요', '오일클렌저 대신 워터타입', '궁금하면 DM 주세요']
    },
    'lash|open': {
      hook: { badge: '이번 주 오픈', title: '이번 주\n*자리* 열었어요', color: '#FFF176' },
      script: ['이번 주 속눈썹펌 자리 열었어요.', '평일 오전 두 자리, 퇴근 후 한 자리 남았어요.', '프로필 링크에서 바로 예약'],
      captions: ['이번 주 자리 열었어요', '평일 오전 두 자리', '퇴근 후 한 자리', '프로필 링크에서 예약']
    },
    'brow|before': {
      hook: { badge: '눈썹 반영구', title: '눈썹 그리는\n*10분*이 사라짐', color: '#FFA726' },
      script: ['눈썹 때문에 화장 10분 걸리던 분.', '눈썹 결만 살려서 그렸더니 아침에 눈썹 그리는 시간이 없어졌어요.', '디자인 상담은 DM으로 주세요'],
      captions: ['눈썹 그리는 시간 10분', '결만 살린 자연눈썹', '아침엔 손 안 대도 돼요', '상담은 DM 주세요']
    },
    'brow|care': {
      hook: { badge: '한 달 차', title: '각질은\n*뜯지* 마세요', color: '#C4B5FD' },
      script: ['반영구 눈썹, 한 달 차에 하는 관리예요.', '각질은 손으로 뜯지 말고, 자외선 차단만 꾸준히 해 주세요.', '리터치 문의는 프로필 링크'],
      captions: ['반영구 눈썹 한 달 차', '각질은 뜯지 마세요', '자외선 차단만 꾸준히', '리터치는 프로필 링크']
    },
    'brow|open': {
      hook: { badge: '12월 오픈', title: '12월 눈썹\n*예약* 오픈', color: '#FFF176' },
      script: ['12월 눈썹 반영구 예약 받아요.', '첫 상담 30분, 디자인 잡고 바로 시술 들어갑니다.', '프로필 링크에서 날짜 확인'],
      captions: ['12월 예약 오픈', '첫 상담 30분', '디자인 잡고 바로 시술', '프로필 링크에서 확인']
    },
    'lip|before': {
      hook: { badge: '입술 반영구', title: '립스틱 없이\n*살아나는* 입술', color: '#FFA726' },
      script: ['입술 색, 립스틱 없이 살아나는 법이에요.', '핏기만 올려서 촉촉해 보이게, 붓기는 이틀이면 가라앉아요.', '상담은 DM으로 편하게 주세요'],
      captions: ['립스틱 없이 사는 입술', '핏기만 올렸어요', '붓기는 이틀이면 끝', '상담은 DM 주세요']
    },
    'lip|care': {
      hook: { badge: '보습이 답', title: '입술 반영구\n*오래* 가는 법', color: '#C4B5FD' },
      script: ['입술 반영구 오래 가려면 보습이 답이에요.', '시술 후 일주일은 립밤만, 뜨거운 국물은 식혀서 드세요.', '관리 문의는 프로필 링크'],
      captions: ['입술 반영구 오래 가는 법', '일주일은 립밤만', '뜨거운 건 식혀서', '문의는 프로필 링크']
    },
    'lip|open': {
      hook: { badge: '마지막 자리', title: '이번 달\n*마지막* 자리', color: '#FFF176' },
      script: ['이번 달 입술 반영구 마지막 자리예요.', '오전 시간대 한 자리만 남았어요.', '프로필 링크에서 예약'],
      captions: ['이번 달 마지막 자리', '오전 한 자리 남았어요', '예약은 프로필 링크']
    },
    'scalp|before': {
      hook: { badge: '두피타투', title: 'M자 라인\n*채웠어요*', color: '#FFA726' },
      script: ['M자 탈모 고민, 두피타투 전후예요.', '머리 라인만 채워도 얼굴형이 달라 보여요.', '상담은 DM으로 주세요'],
      captions: ['M자 라인 두피타투', '머리카락처럼 채웠어요', '얼굴형이 달라 보여요', '상담은 DM 주세요']
    },
    'scalp|care': {
      hook: { badge: '일주일 관리', title: '두피타투\n*첫 사흘* 주의', color: '#C4B5FD' },
      script: ['두피타투 하고 일주일, 이건 꼭 지켜 주세요.', '첫 사흘은 머리 감지 말고, 그 뒤엔 미지근한 물로만 감으세요.', '관리법 문의는 프로필 링크'],
      captions: ['두피타투 일주일 관리', '첫 사흘은 머리 감지 말기', '이후엔 미지근한 물로', '문의는 프로필 링크']
    },
    'scalp|open': {
      hook: { badge: '12월 예약', title: '두피타투\n*예약* 오픈', color: '#FFF176' },
      script: ['두피타투 12월 예약 열었어요.', '상담 20분, 시술 2시간 반이면 끝나요.', '프로필 링크에서 날짜 보기'],
      captions: ['12월 두피타투 예약', '상담 20분 · 시술 2시간 반', '프로필 링크에서 날짜']
    }
  };
  var PROMPT = [
    '지금 내 윈도우 PC에서 작업해 줘. 목표는 폰의 "릴스 스튜디오" 웹앱에서 보낸 편집 요청을, 이 PC에 설치된 캡컷(CapCut)으로 실행해서 mp4로 돌려주는 브릿지 서버를 켜는 거야.',
    '',
    '## 1. 브릿지 내려받기',
    '- 작업 폴더를 하나 정해(예: C:\\Users\\<내계정>\\reels-bridge).',
    '- 공개 저장소 https://github.com/cateyegirl90-ship-it/yeoni 에서 reels-studio/bridge/ 폴더만 받아 와.',
    '  (git clone --depth 1 --filter=blob:none --sparse https://github.com/cateyegirl90-ship-it/yeoni.git  후  git sparse-checkout set reels-studio/bridge)',
    '- 필요한 파일: server.py, capcut_worker.py, requirements.txt, start_bridge.bat, README.md',
    '',
    '## 2. 이 PC의 기존 캡컷 자동화 찾기',
    '- 사용자 폴더 아래에서 캡컷 자동화 코드를 찾아줘. 검색 대상: *.py *.pyw *.ps1 *.bat *.ahk',
    '  키워드: capcut, 캡컷, jianying, pyJianYingDraft, uiautomation, draft_content, CapCut',
    '- 찾은 스크립트가 있으면 bridge/capcut_worker.py 의 CAPCUT 어댑터 부분에 연결해 줘.',
    '  호출 규약은 run_capcut_job(job_dir, spec, log_cb) 하나야.',
    '  - job_dir 안에 clips/ (업로드된 세로 클립들) 와 spec.json 이 있어.',
    '  - spec 에는 captions(컷별 자막 배열), style(프리셋 이름 ohora|bold|lavender + position/weight/stroke/badge), template(title_hook|kitsch_rec|split_compare), hook({badge,title,highlightColor}), splitLabels({left,right}), timing({captionDurationMs,hookDurationMs,zoomPercent,speed}), mix({bgmVolumeDb,sfxCount,outroSec}), ratio "9:16", resolution 1080x1920 이 들어 있어.',
    '  - 완성된 mp4는 job_dir/output.mp4 로 저장해 줘.',
    '- 기존 스크립트를 고칠 때는 원본을 먼저 백업하고, 내 프로젝트 파일은 지우지 마.',
    '- 연결할 스크립트가 없으면 그대로 두고, 브릿지가 ffmpeg 폴백으로 렌더링하게 해 둬(자동 선택).',
    '',
    '## 3. 편집 공식 (레퍼런스 릴스 3편 분석값 · 캡컷 초안에 그대로 적용)',
    '- spec.template 로 인트로/화면 구성을 나눠.',
    '  · title_hook: 상단에 작은 뱃지(hook.badge) + 2줄 훅 타이틀(hook.title, hook.highlightColor 로 *강조* 단어만 색) — spec.timing.hookDurationMs(기본 3.5초) 동안 유지하고 그 뒤엔 페이드아웃. 본문 자막은 화면 중앙 56% 지점.',
    '  · kitsch_rec: 첫 1.5초만 캠코더 프레임(네 모서리 브래킷 + 라벤더 REC 뱃지 + 타임코드 00:00:SS:FF). 자막은 라벤더 글씨 + 흰/검정 이중 외곽선.',
    '  · split_compare: 다크 도트 배경 위 좌우 2분할 카드(왼쪽=홀수 클립, 오른쪽=짝수 클립, 위에 splitLabels.left/right 탭). 자막은 하단 76% 반투명 검정 박스 + 라벤더 글씨.',
    '- 템포: 컷 평균 3.2초, 첫 3초에 2컷(훅 → 바로 전환). 클립 배속 spec.timing.speed(기본 1.15x), 컷마다 spec.timing.zoomPercent(기본 108%) 줌인. 자막 1장 당 spec.timing.captionDurationMs(기본 1.8초), 한 줄 11자(1080 기준 64px).',
    '- 자막 규칙: 1~2줄, 흰색 글씨 + 검은 외곽선(또는 반투명 검정 박스). 한 문장에서 색을 바꾸는 단어는 1~2개(중요 명사·숫자)만.',
    '- 오디오: BGM 은 나레이션보다 mix.bgmVolumeDb(-20dB) 낮게 덕킹. 효과음은 35~45초 기준 mix.sfxCount(14개) — 컷 전환·카드 등장·강조 지점에만.',
    '- 마무리: 마지막 mix.outroSec(3~5초)는 CTA(댓글 키워드·저장·팔로우)와 로고 여백으로.',
    '- 이건 \'있으면 좋은 것\'이 아니라 초안 기본값이야. 캡컷에서 이미 같은 값을 쓰고 있으면 그대로 두고, 다른 값이면 spec 값을 우선해.',
    '',
    '## 4. 실행',
    '- start_bridge.bat 을 실행해(파이썬이 없으면 안내에 따라 설치).',
    '- 서버는 8787 포트, .env 의 BRIDGE_TOKEN 으로 인증해.',
    '- https 주소가 필요해. cloudflared 가 있으면: cloudflared tunnel --url http://localhost:8787',
    '  없으면 winget install --id Cloudflare.cloudflared 로 설치를 제안하고 설치 후 다시 실행해.',
    '- CORS 는 https://cateyegirl90-ship-it.github.io 에서 오는 요청을 허용해 둬.',
    '',
    '## 5. 확인하고 나에게 알려주기',
    '- curl <터널주소>/health 가 {"ok":true,...} 를 돌려주는지 확인.',
    '- 샘플 작업 1건을 만들어 POST /api/jobs 로 자막 스펙을 보내고, GET /api/jobs/{id} 가 done 이 되며 /download 로 mp4가 받아지는지 확인.',
    '- 마지막에 아래 두 줄을 그대로 출력해 줘. 내가 폰 앱에 붙여넣을 거야.',
    '  BRIDGE URL: https://....trycloudflare.com',
    '  BRIDGE TOKEN: <자동 생성된 토큰>',
    '',
    '## 주의',
    '- 토큰과 터널 주소를 외부에 공개하지 말고, 터널 주소가 바뀌면 새 주소를 알려줘.',
    '- 캡컷 자동화가 실패하면 server.py 콘솔 로그와 jobs/<id>/job.json 을 보고 원인을 알려줘.'
  ].join('\n');

  /* ── 상태 ── */
  var state = {
    bridge: { url: '', token: '', status: 'off', engine: '' },
    engine: 'pc',
    style: 'ohora',
    script: '',
    clips: [],
    activeClip: 0,
    jobs: [],
    cutMs: CUT_MS,
    template: 'title_hook',
    hook: { badge: DEMO_HOOK.badge, title: DEMO_HOOK.title, color: DEMO_HOOK.color },
    splitLabels: { left: '시술 전', right: '시술 후' },
    hookMs: HOOK_MS,
    zoomPct: ZOOM_PCT,
    speed: SPEED,
    preset: { treatment: '', purpose: '' },
    preview: { playing: true, index: 0, elapsed: 0, timer: null, videoEl: null, mediaKey: null },
    currentJob: null
  };

  var el = {};
  function cache() {
    el.connPill = $('#connPill');
    el.connPillText = $('#connPillText');
    el.studioConnText = $('#studioConnText');
    el.studioConnChip = $('#studioConnChip');
    el.engineHint = $('#engineHint');
    el.clipList = $('#clipList');
    el.clipCount = $('#clipCount');
    el.clipInput = $('#clipInput');
    el.addClipBtn = $('#addClipBtn');
    el.sampleBtn = $('#sampleBtn');
    el.scriptInput = $('#scriptInput');
    el.captionInput = $('#captionInput');
    el.cutCount = $('#cutCount');
    el.presetList = $('#presetList');
    el.phoneFrame = $('#phoneFrame');
    el.frameMedia = $('#frameMedia');
    el.frameCaption = $('#frameCaption');
    el.frameProgress = $('#frameProgress');
    el.frameStyleName = $('#frameStyleName');
    el.previewBadge = $('#previewBadge');
    el.cutNowLabel = $('#cutNowLabel');
    el.playBtn = $('#playBtn');
    el.restartBtn = $('#restartBtn');
    el.cutDur = $('#cutDur');
    el.statusSub = $('#statusSub');
    el.engineSummary = $('#engineSummary');
    el.engineFold = $('#engineFold');
    el.clipEdit = $('#clipEdit');
    el.presetTreatments = $('#presetTreatments');
    el.presetPurposes = $('#presetPurposes');
    el.presetHint = $('#presetHint');
    el.scriptToCuts = $('#scriptToCuts');
    el.scriptClear = $('#scriptClear');
    el.dock = $('#actionDock');
    el.dockPreview = $('#dockPreview');
    el.dockHint = $('#dockHint');
    el.renderBtn = $('#dockRender');
    el.jobProgress = $('#jobProgress');
    el.progChip = $('#progChip');
    el.progBar = $('#progBar');
    el.progLabel = $('#progLabel');
    el.progLog = $('#progLog');
    el.progResult = $('#progResult');
    el.progVideo = $('#progVideo');
    el.progDownload = $('#progDownload');
    el.jobList = $('#jobList');
    el.jobCount = $('#jobCount');
    el.bridgeUrl = $('#bridgeUrl');
    el.bridgeToken = $('#bridgeToken');
    el.bridgeChip = $('#bridgeChip');
    el.bridgeStatus = $('#bridgeStatus');
    el.promptPreview = $('#promptPreview');
    el.copyPrompt = $('#copyPrompt');
    el.copyHint = $('#copyHint');
    el.toast = $('#toast');
    el.modal = $('#modal');
    el.templateList = $('#templateList');
    el.templateName = $('#templateName');
    el.hookFields = $('#hookFields');
    el.hookBadge = $('#hookBadge');
    el.hookTitle = $('#hookTitle');
    el.hookColors = $('#hookColors');
    el.hookHint = $('#hookHint');
    el.splitFields = $('#splitFields');
    el.splitLeft = $('#splitLeft');
    el.splitRight = $('#splitRight');
    el.frameHook = $('#frameHook');
    el.hookBadgeOut = $('#hookBadgeOut');
    el.hookTitleOut = $('#hookTitleOut');
    el.frameRec = $('#frameRec');
    el.recTimecode = $('#recTimecode');
    el.frameSplit = $('#frameSplit');
    el.splitShotLeft = $('#splitShotLeft');
    el.splitShotRight = $('#splitShotRight');
    el.splitLabelLeft = $('#splitLabelLeft');
    el.splitLabelRight = $('#splitLabelRight');
    el.paceZoom = $('#paceZoom');
    el.paceSpeed = $('#paceSpeed');
    el.paceHook = $('#paceHook');
  }

  /* ── 저장 ── */
  function save(key, val) { try { localStorage.setItem(key, typeof val === 'string' ? val : JSON.stringify(val)); } catch (e) {} }
  function load(key, fallback) {
    try {
      var raw = localStorage.getItem(key);
      if (raw === null) return fallback;
      return raw;
    } catch (e) { return fallback; }
  }
  function loadJSON(key, fallback) {
    var raw = load(key, null);
    if (!raw) return fallback;
    try { return JSON.parse(raw); } catch (e) { return fallback; }
  }

  /* ── 토스트 / 모달 ── */
  var toastTimer = null;
  function toast(msg, ms) {
    el.toast.textContent = msg;
    el.toast.hidden = false;
    requestAnimationFrame(function () { el.toast.classList.add('show'); });
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      el.toast.classList.remove('show');
      setTimeout(function () { el.toast.hidden = true; }, 260);
    }, ms || 2600);
  }
  function openModal() {
    el.modal.hidden = false;
  }
  function closeModal() { el.modal.hidden = true; }

  /* ── 탭 ── */
  function setTab(name, push) {
    $$('.tab').forEach(function (b) {
      var on = b.dataset.tab === name;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    $$('.panel').forEach(function (p) {
      var on = p.id === 'panel-' + name;
      p.classList.toggle('is-active', on);
      p.hidden = !on;
    });
    if (name === 'jobs') renderJobs();
    el.dock.hidden = name !== 'studio';
    document.body.classList.toggle('has-dock', name === 'studio');
    if (push !== false) {
      try { history.replaceState(null, '', '#' + name); } catch (e) {}
    }
    window.scrollTo({ top: 0, behavior: 'instant' in window ? 'instant' : 'auto' });
  }

  /* ── 자막 파싱 ── */
  function getCaptions() {
    return el.captionInput.value.split('\n')
      .map(function (l) { return l.replace(/\s+/g, ' ').trim(); })
      .filter(function (l) { return l.length > 0; });
  }

  /* ── 9:16 프리뷰 (자막 컷에 맞춰 클립이 넘어감) ── */
  function frameStyleName() { return STYLES[state.style].name; }

  function mediaClipIndex() {
    if (!state.clips.length) return -1;
    var caps = getCaptions();
    if (!caps.length) return Math.min(state.activeClip, state.clips.length - 1);
    return Math.min(state.preview.index, state.clips.length - 1);
  }

  function setMediaFor(clipIndex) {
    var clip = clipIndex >= 0 ? state.clips[clipIndex] : null;
    var key = clip ? clip.id : '__none__';
    if (state.preview.mediaKey === key) return;
    state.preview.mediaKey = key;
    if (!clip) {
      el.frameMedia.innerHTML = '<div class="sample-bg b0"></div><div class="sample-grain"></div>';
      state.preview.videoEl = null;
      return;
    }
    if (clip.kind === 'video' && clip.url) {
      el.frameMedia.innerHTML = '<video id="frameVideo" playsinline muted loop></video>';
      var v = $('#frameVideo', el.frameMedia);
      v.src = clip.url;
      v.muted = true;
      v.loop = true;
      state.preview.videoEl = v;
      v.play().catch(function () {});
      return;
    }
    var variant = clip.kind === 'sample' ? (clip.variant % 3) : (clipIndex % 3);
    el.frameMedia.innerHTML = '<div class="sample-bg b' + variant + '"></div><div class="sample-grain"></div>';
    state.preview.videoEl = null;
  }

  /* ── 템플릿 · 훅 타이틀 · REC · 2분할 ── */
  function hookLines() {
    return String(state.hook.title || '').split('\n')
      .map(function (l) { return l.replace(/\s+/g, ' ').trim(); })
      .filter(function (l) { return l.length > 0; })
      .slice(0, 2);
  }

  function hookTextLines() { return hookLines(); }

  function fillHookLine(node, line, color) {
    line.split(/(\*[^*]+\*)/).forEach(function (part) {
      if (!part) return;
      if (/^\*[^*]+\*$/.test(part)) {
        var b = document.createElement('b');
        b.textContent = part.slice(1, -1);
        b.style.color = color;
        node.appendChild(b);
      } else {
        node.appendChild(document.createTextNode(part));
      }
    });
  }

  function pad2(n) { return ('0' + n).slice(-2); }

  function paintTimecode() {
    if (!el.recTimecode) return;
    var frames = Math.floor((state.preview.elapsed || 0) / 1000 * 30);
    var ff = frames % 30;
    var ss = Math.floor(frames / 30) % 60;
    var mm = Math.floor(frames / 1800) % 60;
    el.recTimecode.textContent = '00:' + pad2(mm) + ':' + pad2(ss) + ':' + pad2(ff);
  }

  function updateHookVisibility() {
    if (el.frameHook) {
      var hide = state.hookMs > 0 && (state.preview.elapsed || 0) > state.hookMs;
      el.frameHook.classList.toggle('is-out', !!hide);
    }
    if (el.frameRec) {
      el.frameRec.classList.toggle('is-out', (state.preview.elapsed || 0) > 1600);
    }
  }

  function paintHook() {
    if (!el.frameHook) return;
    var on = state.template === 'title_hook';
    var lines = hookLines();
    var badge = String(state.hook.badge || '').trim();
    el.frameHook.hidden = !on;
    el.phoneFrame.classList.toggle('hook-on', on && (badge.length > 0 || lines.length > 0));
    el.phoneFrame.style.setProperty('--hook-color', state.hook.color);
    el.hookBadgeOut.hidden = !badge;
    el.hookBadgeOut.textContent = badge;
    el.hookTitleOut.innerHTML = '';
    lines.forEach(function (line) {
      var s = document.createElement('span');
      s.className = 'hook-line';
      fillHookLine(s, line, state.hook.color);
      el.hookTitleOut.appendChild(s);
    });
    el.hookTitleOut.hidden = lines.length === 0;
  }

  function splitPairClips() {
    var caps = getCaptions();
    var i = caps.length ? Math.min(state.preview.index, caps.length - 1) : 0;
    var left = state.clips[i * 2] || state.clips[0] || null;
    var right = state.clips[i * 2 + 1] || state.clips[1] || left;
    return [left, right];
  }

  function fillShot(node, clip, fallback) {
    if (!node) return;
    node.innerHTML = '';
    if (!clip) {
      node.className = 'split-shot sg' + (fallback % 3);
      node.style.backgroundImage = '';
      return;
    }
    node.className = 'split-shot' + (clip.kind === 'sample' ? ' sg' + (clip.variant % 3) : '');
    node.style.backgroundImage = clip.thumb ? 'url(' + clip.thumb + ')' : '';
    if (clip.kind === 'video' && clip.url) {
      var v = document.createElement('video');
      v.src = clip.url;
      v.muted = true;
      v.loop = true;
      v.playsInline = true;
      v.setAttribute('playsinline', '');
      node.appendChild(v);
      v.play().catch(function () {});
    }
  }

  function paintSplit() {
    if (!el.frameSplit) return;
    var pair = splitPairClips();
    fillShot(el.splitShotLeft, pair[0], 0);
    fillShot(el.splitShotRight, pair[1], 1);
    el.splitLabelLeft.textContent = (state.splitLabels.left || '').trim() || 'BEFORE';
    el.splitLabelRight.textContent = (state.splitLabels.right || '').trim() || 'AFTER';
  }

  function paintTemplateLayers() {
    el.phoneFrame.dataset.template = state.template;
    el.frameSplit.hidden = state.template !== 'split_compare';
    el.frameRec.hidden = state.template !== 'kitsch_rec';
    el.frameMedia.hidden = state.template === 'split_compare';
    if (state.template === 'split_compare') paintSplit();
    paintHook();
    paintTimecode();
    updateHookVisibility();
  }

  function paintCaption(animate) {
    var caps = getCaptions();
    var style = STYLES[state.style];
    el.phoneFrame.dataset.style = style.key;
    el.frameStyleName.textContent = style.name;

    setMediaFor(mediaClipIndex());
    paintTemplateLayers();

    var text = caps.length ? caps[Math.min(state.preview.index, caps.length - 1)] : '자막을 적으면 여기에 바로 보여요';
    var apply = function () {
      el.frameCaption.innerHTML = '';
      var span = document.createElement('span');
      span.className = 'cap-line';
      span.textContent = text;
      el.frameCaption.appendChild(span);
      el.frameCaption.classList.toggle('long', text.length > 26);
    };
    if (animate) {
      el.frameCaption.classList.add('swap');
      setTimeout(function () { apply(); el.frameCaption.classList.remove('swap'); }, 130);
    } else {
      apply();
    }

    var cut = caps.length ? Math.min(state.preview.index, caps.length - 1) : 0;
    el.previewBadge.textContent = caps.length
      ? (cut + 1) + ' / ' + caps.length + ' 컷'
      : '자막 없음';
    var map = '';
    if (state.clips.length) map = ' · 클립 ' + (Math.min(cut, state.clips.length - 1) + 1) + '/' + state.clips.length;
    el.cutNowLabel.textContent = caps.length
      ? (cut + 1) + '/' + caps.length + '컷' + map
      : '자막을 적어 주세요';
    updateDock();
  }

  function resetPreview(animate) {
    state.preview.index = 0;
    state.preview.elapsed = 0;
    el.frameProgress.style.width = '0%';
    paintCaption(!!animate);
  }

  function tick() {
    if (!state.preview.playing) return;
    var caps = getCaptions();
    if (!caps.length) { el.frameProgress.style.width = '0%'; return; }
    state.preview.elapsed += 100;
    var cutMs = state.cutMs || CUT_MS;
    var total = caps.length * cutMs;
    if (state.preview.elapsed >= total) state.preview.elapsed = 0;
    var idx = Math.floor(state.preview.elapsed / cutMs);
    if (idx !== state.preview.index) {
      state.preview.index = idx;
      paintCaption(true);
      if (state.preview.videoEl) {
        try { state.preview.videoEl.currentTime = 0; state.preview.videoEl.play().catch(function () {}); } catch (e) {}
      }
    }
    el.frameProgress.style.width = ((state.preview.elapsed % cutMs) / cutMs * 100) + '%';
    paintTimecode();
    updateHookVisibility();
  }

  function startPreview() {
    if (state.preview.timer) clearInterval(state.preview.timer);
    state.preview.timer = setInterval(tick, 100);
    el.playBtn.textContent = state.preview.playing ? '❚❚' : '▶︎';
  }
  function setPlaying(on) {
    state.preview.playing = on;
    el.playBtn.textContent = on ? '❚❚' : '▶︎';
    el.playBtn.setAttribute('aria-label', on ? '일시정지' : '재생');
    if (state.preview.videoEl) {
      if (on) state.preview.videoEl.play().catch(function () {});
      else state.preview.videoEl.pause();
    }
    if (on) paintCaption(false);
  }

  function setCutMs(ms) {
    state.cutMs = ms;
    save(LS.cutMs, String(ms));
    paintCutDur();
    state.preview.elapsed = 0;
    resetPreview(false);
  }

  function paintCutDur() {
    if (!el.cutDur) return;
    $$('#cutDur button').forEach(function (b) {
      var on = Number(b.dataset.ms) === state.cutMs;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-checked', on ? 'true' : 'false');
    });
  }

  /* ── 하단 독 요약 ── */
  function updateDock() {
    if (!el.dockHint) return;
    var caps = getCaptions().length;
    var clips = state.clips.length;
    var on = state.bridge.status === 'on';
    var parts = [];
    parts.push(caps ? '자막 ' + caps + '컷' : '자막 없음');
    parts.push(clips ? '클립 ' + clips + '개' : '클립 없음');
    if (caps && clips && caps !== clips) parts.push('컷·클립 수가 달라 순서대로 맞춰요');
    parts.push(on ? 'PC 연결됨' : 'PC 미연결');
    el.dockHint.textContent = parts.join(' · ');
  }

  /* ── 클립 ── */
  function fmtDur(sec) {
    if (!sec || isNaN(sec)) return '';
    var s = Math.round(sec);
    return Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2);
  }

  function renderClips() {
    el.clipList.innerHTML = '';
    state.clips.forEach(function (c, i) {
      var d = document.createElement('div');
      d.className = 'clip' + (i === state.activeClip ? ' is-active' : '');
      d.dataset.index = String(i);

      var thumb = document.createElement('div');
      thumb.className = 'clip-thumb' + (c.kind === 'sample' ? ' sample-' + (c.variant % 3) : '');
      if (c.thumb) thumb.style.backgroundImage = 'url(' + c.thumb + ')';
      d.appendChild(thumb);

      var top = document.createElement('div');
      top.className = 'clip-top';
      var idx = document.createElement('span');
      idx.className = 'clip-idx';
      idx.textContent = String(i + 1);
      var del = document.createElement('button');
      del.className = 'clip-del';
      del.type = 'button';
      del.setAttribute('aria-label', (i + 1) + '번 클립 빼기');
      del.textContent = '✕';
      del.addEventListener('click', function (ev) { ev.stopPropagation(); removeClip(i); });
      top.appendChild(idx);
      top.appendChild(del);
      d.appendChild(top);

      if (c.duration) {
        var dur = document.createElement('span');
        dur.className = 'clip-dur';
        dur.textContent = fmtDur(c.duration);
        d.appendChild(dur);
      }

      var foot = document.createElement('div');
      foot.className = 'clip-foot';
      var nm = document.createElement('span');
      nm.className = 'clip-name';
      nm.textContent = c.name;
      foot.appendChild(nm);
      d.appendChild(foot);

      d.addEventListener('click', function () {
        state.activeClip = i;
        renderClips();
        paintCaption(false);
      });

      el.clipList.appendChild(d);
    });

    var add = document.createElement('button');
    add.type = 'button';
    add.className = 'clip-add';
    add.innerHTML = '<span>＋</span>클립';
    add.setAttribute('aria-label', '영상 클립 추가');
    add.addEventListener('click', function () { el.clipInput.click(); });
    el.clipList.appendChild(add);

    el.clipCount.textContent = state.clips.length + '개';
    renderClipEdit();
    updateDock();
  }

  function renderClipEdit() {
    var i = state.activeClip;
    var c = state.clips[i];
    el.clipEdit.innerHTML = '';
    if (!c) { el.clipEdit.hidden = true; return; }
    el.clipEdit.hidden = false;

    var title = document.createElement('p');
    title.className = 'clip-edit-title';
    title.textContent = (i + 1) + '번 ' + c.name + ' · 순서를 바꾸면 앞 컷부터 나가요';
    el.clipEdit.appendChild(title);

    var ops = [
      { label: '⤒ 맨 앞', disabled: i === 0, run: function () { moveClip(i, -i); } },
      { label: '◀ 앞으로', disabled: i === 0, run: function () { moveClip(i, -1); } },
      { label: '뒤로 ▶', disabled: i === state.clips.length - 1, run: function () { moveClip(i, 1); } },
      { label: '✕ 빼기', cls: 'danger', run: function () { removeClip(i); } }
    ];
    ops.forEach(function (op) {
      var b = document.createElement('button');
      b.type = 'button';
      b.textContent = op.label;
      if (op.cls) b.className = op.cls;
      b.disabled = !!op.disabled;
      b.addEventListener('click', op.run);
      el.clipEdit.appendChild(b);
    });
  }

  function moveClip(i, delta) {
    var j = i + delta;
    if (j < 0 || j >= state.clips.length || j === i) return;
    var c = state.clips.splice(i, 1)[0];
    state.clips.splice(j, 0, c);
    state.activeClip = j;
    state.preview.mediaKey = null;
    renderClips();
    paintCaption(false);
  }

  function removeClip(i) {
    var c = state.clips[i];
    if (c && c.url) { try { URL.revokeObjectURL(c.url); } catch (e) {} }
    state.clips.splice(i, 1);
    if (state.activeClip >= state.clips.length) state.activeClip = Math.max(0, state.clips.length - 1);
    state.preview.mediaKey = null;
    renderClips();
    paintCaption(false);
    toast(state.clips.length ? '클립을 지웠어요' : '클립을 모두 지웠어요. 샘플로 미리 볼 수 있어요');
  }

  function addSampleClips() {
    var variants = [0, 1, 2];
    for (var i = 0; i < 3; i++) {
      if (state.clips.length >= MAX_CLIPS) break;
      state.clips.push({ id: 'sample-' + Date.now() + '-' + i, kind: 'sample', name: '샘플 컷 ' + (i + 1), variant: variants[i] });
    }
    state.activeClip = 0;
    state.preview.mediaKey = null;
    renderClips();
    if (!getCaptions().length) {
      el.captionInput.value = DEMO_CAPTIONS;
      el.cutCount.textContent = getCaptions().length + '컷';
      if (!el.scriptInput.value.trim()) el.scriptInput.value = DEMO_SCRIPT;
      resetPreview(false);
      saveDraft();
    }
    paintCaption(false);
    toast('샘플 3컷을 넣었어요. 자막을 바꾸면 프리뷰가 바로 따라와요');
  }

  /* ── 시술 × 목적 1탭 프리셋 ── */
  function findName(list, key) {
    for (var i = 0; i < list.length; i++) if (list[i].key === key) return list[i].name;
    return '';
  }

  function renderPresetChips() {
    if (!el.presetTreatments) return;
    el.presetTreatments.innerHTML = '';
    TREATMENTS.forEach(function (t) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'p-chip' + (state.preset.treatment === t.key ? ' is-active' : '');
      b.textContent = t.name;
      b.dataset.key = t.key;
      b.setAttribute('aria-pressed', state.preset.treatment === t.key ? 'true' : 'false');
      b.addEventListener('click', function () { pickPreset('treatment', t.key); });
      el.presetTreatments.appendChild(b);
    });
    el.presetPurposes.innerHTML = '';
    PURPOSES.forEach(function (p) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'p-chip' + (state.preset.purpose === p.key ? ' is-active' : '');
      b.textContent = p.name;
      b.dataset.key = p.key;
      b.setAttribute('aria-pressed', state.preset.purpose === p.key ? 'true' : 'false');
      b.addEventListener('click', function () { pickPreset('purpose', p.key); });
      el.presetPurposes.appendChild(b);
    });
  }

  function pickPreset(kind, key) {
    if (kind === 'treatment') state.preset.treatment = state.preset.treatment === key ? '' : key;
    else state.preset.purpose = state.preset.purpose === key ? '' : key;
    renderPresetChips();
    if (state.preset.treatment && state.preset.purpose) applyPreset();
    else el.presetHint.textContent = state.preset.treatment || state.preset.purpose
      ? '이제 ' + (state.preset.treatment ? '목적' : '시술') + '을 하나 눌러 주세요.'
      : '둘 다 누르면 대본과 자막이 한 번에 채워져요.';
    var picked = (kind === 'treatment' ? el.presetTreatments : el.presetPurposes).querySelector('.p-chip.is-active');
    if (picked) { try { picked.scrollIntoView({ block: 'nearest', inline: 'nearest' }); } catch (e) {} }
  }

  function applyPreset() {
    var p = PRESETS[state.preset.treatment + '|' + state.preset.purpose];
    if (!p) return;
    el.scriptInput.value = p.script.join('\n');
    el.captionInput.value = p.captions.join('\n');
    el.cutCount.textContent = p.captions.length + '컷';
    if (p.hook) {
      state.hook = { badge: p.hook.badge, title: p.hook.title, color: p.hook.color };
      el.hookBadge.value = state.hook.badge;
      el.hookTitle.value = state.hook.title;
      setHookColor(state.hook.color);
    }
    state.preview.index = 0;
    state.preview.elapsed = 0;
    paintCaption(false);
    saveDraft();
    el.presetHint.textContent = findName(TREATMENTS, state.preset.treatment) + ' · ' + findName(PURPOSES, state.preset.purpose) +
      ' 문구를 채웠어요. 날짜·자리 수만 고쳐 쓰면 돼요.';
    toast('대본과 자막 ' + p.captions.length + '컷을 채웠어요');
  }

  /* ── 대본 → 자막 컷 나누기 ── */
  function splitLong(s) {
    if (s.length <= 22) return [s];
    var mid = s.length / 2;
    var idx = -1, best = 1e9;
    for (var i = 0; i < s.length; i++) {
      if (s.charAt(i) !== ' ') continue;
      var d = Math.abs(i - mid);
      if (d < best) { best = d; idx = i; }
    }
    if (idx < 0) return [s];
    var a = s.slice(0, idx).trim(), b = s.slice(idx + 1).trim();
    if (!a || !b) return [s];
    return splitLong(a).concat(splitLong(b));
  }

  function splitScript(text) {
    var out = [];
    text.split(/\n+/).forEach(function (line) {
      line = line.trim();
      if (!line) return;
      var sents = line.match(/[^.?!…]+[.?!…]?/g) || [line];
      sents.forEach(function (s) {
        s = s.replace(/^[\s·•\-–]+/, '').replace(/[.?!…]+$/, '').trim();
        if (!s) return;
        splitLong(s).forEach(function (piece) {
          if (piece) out.push(piece);
        });
      });
    });
    return out;
  }

  function splitScriptToCuts() {
    var raw = el.scriptInput.value.trim();
    if (!raw) { toast('대본을 먼저 적어 주세요'); el.scriptInput.focus(); return; }
    var cuts = splitScript(raw).slice(0, 40);
    if (!cuts.length) { toast('나눌 문장을 찾지 못했어요'); return; }
    el.captionInput.value = cuts.join('\n');
    el.cutCount.textContent = cuts.length + '컷';
    state.preview.index = 0;
    state.preview.elapsed = 0;
    paintCaption(false);
    saveDraft();
    el.captionInput.scrollIntoView({ behavior: 'smooth', block: 'center' });
    toast('대본을 자막 ' + cuts.length + '컷으로 나눴어요');
  }

  function videoThumb(file) {
    return new Promise(function (resolve) {
      var v = document.createElement('video');
      var done = false;
      var finish = function (obj) { if (done) return; done = true; resolve(obj); };
      try {
        v.preload = 'metadata';
        v.muted = true;
        v.playsInline = true;
        v.setAttribute('playsinline', '');
        v.src = URL.createObjectURL(file);
      } catch (e) { return finish({}); }
      v.onloadeddata = function () {
        try { v.currentTime = Math.min(0.2, (v.duration || 1) / 2); } catch (e) {}
      };
      v.onseeked = function () {
        try {
          var cw = 126, ch = 224;
          var c = document.createElement('canvas');
          c.width = cw; c.height = ch;
          var ctx = c.getContext('2d');
          var vw = v.videoWidth || 9, vh = v.videoHeight || 16;
          var scale = Math.max(cw / vw, ch / vh);
          var dw = vw * scale, dh = vh * scale;
          ctx.drawImage(v, (cw - dw) / 2, (ch - dh) / 2, dw, dh);
          finish({ thumb: c.toDataURL('image/jpeg', 0.72), duration: v.duration && isFinite(v.duration) ? v.duration : 0 });
        } catch (e) { finish({}); }
      };
      v.onerror = function () { finish({}); };
      setTimeout(function () { finish({}); }, 5000);
    });
  }

  function addFiles(files) {
    var list = Array.prototype.slice.call(files || []);
    if (!list.length) return;
    var room = MAX_CLIPS - state.clips.length;
    if (room <= 0) { toast('클립은 최대 ' + MAX_CLIPS + '개까지예요'); return; }
    if (list.length > room) {
      list = list.slice(0, room);
      toast('클립은 최대 ' + MAX_CLIPS + '개라 ' + room + '개만 넣었어요');
    }
    var totalBytes = 0;
    list.forEach(function (file, i) {
      var clip = {
        id: 'v-' + Date.now() + '-' + i,
        kind: 'video',
        name: file.name.replace(/\.[^.]+$/, '').slice(0, 18),
        file: file,
        url: URL.createObjectURL(file),
        thumb: null,
        duration: 0
      };
      state.clips.push(clip);
      totalBytes += file.size || 0;
      videoThumb(file).then(function (info) {
        clip.thumb = info.thumb || null;
        clip.duration = info.duration || 0;
        renderClips();
      });
    });
    if (state.clips.length === list.length) state.activeClip = 0;
    state.preview.mediaKey = null;
    renderClips();
    paintCaption(false);
    if (totalBytes > 120 * 1024 * 1024) toast('파일이 커서 업로드에 시간이 걸릴 수 있어요');
  }

  /* ── 템플릿 선택 ── */
  function setTemplate(key) {
    if (!TEMPLATES[key]) return;
    var before = state.template;
    state.template = key;
    state.preview.elapsed = 0;
    $$('.tpl').forEach(function (b) {
      var on = b.dataset.template === key;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-checked', on ? 'true' : 'false');
    });
    el.templateName.textContent = TEMPLATES[key].name;
    el.hookFields.hidden = key !== 'title_hook';
    el.splitFields.hidden = key !== 'split_compare';
    el.hookHint.textContent = key === 'title_hook'
      ? '훅 타이틀은 앞 ' + (state.hookMs ? (state.hookMs / 1000).toFixed(1) + '초' : '내내') + ' 화면 위에 떠요. *단어* 로 감싸면 그 단어만 강조색이 돼요.'
      : '훅 타이틀·뱃지는 훅 타이틀+자막 포맷에서 써요. 이 포맷은 자막 표정만 바뀌어요.';
    paintCaption(false);
    save(LS.template, key);
    if (before !== key) toast(TEMPLATES[key].name + ' 포맷으로 바꿨어요');
  }

  function setHookColor(color) {
    var hit = null;
    HIGHLIGHTS.forEach(function (h) { if (h.color.toLowerCase() === String(color).toLowerCase()) hit = h; });
    state.hook.color = hit ? hit.color : color;
    $$('.hl-chip').forEach(function (b) {
      var on = b.dataset.color.toLowerCase() === state.hook.color.toLowerCase();
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-checked', on ? 'true' : 'false');
    });
    paintHook();
    saveHook();
  }

  function saveHook() { save(LS.hook, state.hook); }

  function savePace() {
    save(LS.pace, { zoom: state.zoomPct, speed: state.speed, hookMs: state.hookMs });
  }

  function paintPace() {
    if (!el.paceZoom) return;
    var zoomOn = state.zoomPct > 100;
    el.paceZoom.classList.toggle('is-active', zoomOn);
    el.paceZoom.setAttribute('aria-pressed', zoomOn ? 'true' : 'false');
    el.paceZoom.textContent = zoomOn ? '컷당 줌 ' + state.zoomPct + '%' : '컷당 줌 끔';
    var spOn = state.speed > 1.001;
    el.paceSpeed.classList.toggle('is-active', spOn);
    el.paceSpeed.setAttribute('aria-pressed', spOn ? 'true' : 'false');
    el.paceSpeed.textContent = '배속 ' + (spOn ? String(state.speed) : '1.0') + 'x';
    var holdOn = state.hookMs > 0;
    el.paceHook.classList.toggle('is-active', holdOn);
    el.paceHook.setAttribute('aria-pressed', holdOn ? 'true' : 'false');
    el.paceHook.textContent = holdOn ? '훅 ' + (state.hookMs / 1000).toFixed(1) + '초' : '훅 끝까지';
    updateHookVisibility();
  }

  /* ── 스타일 ── */
  function setStyle(key, animate) {
    if (!STYLES[key]) return;
    state.style = key;
    $$('.preset').forEach(function (b) {
      var on = b.dataset.style === key;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-checked', on ? 'true' : 'false');
    });
    paintCaption(!!animate);
    saveDraft();
  }

  /* ── 엔진 모드 ── */
  function setEngine(mode) {
    state.engine = mode;
    $$('.seg').forEach(function (b) {
      var on = b.dataset.engine === mode;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    if (mode === 'pc') {
      el.engineHint.textContent = '클립을 올리고 자막만 정하면, 이 PC의 캡컷이 대신 편집해 mp4로 돌려줍니다.';
      el.renderBtn.textContent = '🚀 릴스 만들기';
      el.renderBtn.disabled = false;
      el.engineSummary.textContent = '엔진 · PC 캡컷 원격 (1단계)';
    } else {
      el.engineHint.textContent = '2단계 웹 자체 렌더링은 같은 spec을 브라우저에서 그리는 엔진이에요. 지금은 준비 중이라 PC 캡컷으로 만들어집니다.';
      el.renderBtn.textContent = '🎨 웹 렌더링 준비 중 (2단계)';
      el.renderBtn.disabled = true;
      el.engineSummary.textContent = '엔진 · 웹 자체 렌더링 (2단계 예정)';
      toast('2단계 웹 렌더러는 준비 중이에요. 지금은 PC 캡컷으로 만들 수 있어요');
    }
    updateDock();
    save(LS.engine, mode);
  }

  /* ── 연결 상태 ── */
  function renderConn() {
    var on = state.bridge.status === 'on';
    var checking = state.bridge.status === 'checking';
    var error = state.bridge.status === 'error';

    el.connPill.dataset.state = checking ? 'checking' : (on ? 'on' : (error ? 'error' : 'off'));
    el.connPillText.textContent = checking ? '연결 확인 중' : (on ? 'PC 연결됨' : (error ? '연결 실패' : 'PC 미연결'));

    el.studioConnText.textContent = on
      ? 'PC 연결됨 · 캡컷이 바로 시작돼요'
      : (checking ? 'PC 연결 확인 중…' : '데모 미리보기 · PC 미연결');
    el.statusSub.textContent = on
      ? '누르면 캡컷이 편집해 mp4로 돌려줘요.'
      : 'PC를 연결하면 캡컷이 실제 mp4까지 만들어 줘요.';
    el.studioConnChip.textContent = on ? 'LIVE' : (checking ? '…' : 'DEMO');
    el.studioConnChip.className = 'chip ' + (on ? 'chip-ok' : 'chip-muted');

    el.bridgeChip.textContent = on ? '연결됨' : (error ? '실패' : '미연결');
    el.bridgeChip.className = 'chip ' + (on ? 'chip-ok' : (error ? 'chip-danger' : 'chip-muted'));
    updateDock();
  }

  /* ── 브릿지 통신 ── */
  function normUrl(raw) {
    var u = (raw || '').trim();
    if (!u) return '';
    if (!/^https?:\/\//i.test(u)) {
      var isPrivate = /^(localhost|127\.|192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.)/.test(u);
      u = (isPrivate ? 'http://' : 'https://') + u;
    }
    return u.replace(/\/+$/, '');
  }

  function apiPath(path) {
    return state.bridge.url.replace(/\/+$/, '') + path;
  }

  async function apiFetch(path, opts, timeoutMs) {
    var headers = Object.assign({}, (opts && opts.headers) || {});
    if (state.bridge.token) headers.Authorization = 'Bearer ' + state.bridge.token;
    var ctrl = ('AbortController' in window) ? new AbortController() : null;
    var timer = ctrl ? setTimeout(function () { ctrl.abort(); }, timeoutMs || 30000) : null;
    try {
      var res = await fetch(apiPath(path), Object.assign({}, opts || {}, {
        headers: headers,
        signal: ctrl ? ctrl.signal : undefined,
        mode: 'cors'
      }));
      var text = await res.text();
      var data = null;
      try { data = text ? JSON.parse(text) : null; } catch (e) { data = { raw: text }; }
      if (!res.ok) {
        var err = new Error((data && (data.detail || data.message)) || ('HTTP ' + res.status));
        err.status = res.status;
        throw err;
      }
      return data;
    } finally {
      if (timer) clearTimeout(timer);
    }
  }

  function friendlyError(e) {
    if (e && e.name === 'AbortError') return '응답이 너무 늦어요. PC 브릿지가 켜져 있는지 확인해 주세요.';
    if (e && e.status === 401) return '토큰이 맞지 않아요. PC의 .env BRIDGE_TOKEN 값을 다시 붙여 주세요.';
    if (e && e.status === 404) return '브릿지 주소나 작업 ID를 찾지 못했어요. 주소 끝에 / 가 없는지 확인해 주세요.';
    if (e && e.status === 413) return '파일이 너무 커요. 클립을 줄이거나 짧게 잘라 주세요.';
    if (e && e.status >= 500) return 'PC 쪽에서 작업이 실패했어요. 브릿지 콘솔 로그를 확인해 주세요.';
    if (e instanceof TypeError) return 'PC 브릿지에 닿지 않아요. ① PC에서 start_bridge.bat 이 켜져 있는지 ② 터널 주소가 바뀌지 않았는지 확인해 주세요.';
    return (e && e.message) || '알 수 없는 오류가 났어요.';
  }

  async function checkHealth(silent) {
    if (!state.bridge.url) {
      state.bridge.status = 'off';
      renderConn();
      if (!silent) toast('먼저 PC 브릿지 주소를 넣어 주세요');
      return false;
    }
    state.bridge.status = 'checking';
    renderConn();
    if (!silent) {
      el.bridgeStatus.hidden = false;
      el.bridgeStatus.className = 'status-line wait';
      el.bridgeStatus.textContent = '연결을 확인하고 있어요…';
    }
    var t0 = Date.now();
    try {
      var data = await apiFetch('/health', { method: 'GET' }, 12000);
      var ms = Date.now() - t0;
      state.bridge.status = 'on';
      state.bridge.engine = (data && (data.engine || data.mode)) || 'capcut';
      renderConn();
      if (!silent) {
        el.bridgeStatus.hidden = false;
        el.bridgeStatus.className = 'status-line';
        el.bridgeStatus.textContent = '연결됐어요 · ' + ms + 'ms · 엔진 ' + state.bridge.engine +
          (data && data.capcut ? ' · 캡컷 어댑터 확인' : '');
      }
      return true;
    } catch (e) {
      state.bridge.status = 'error';
      renderConn();
      if (!silent) {
        el.bridgeStatus.hidden = false;
        el.bridgeStatus.className = 'status-line err';
        el.bridgeStatus.textContent = friendlyError(e);
      }
      return false;
    }
  }

  /* ── spec ── */
  function buildSpec(captions) {
    var st = STYLES[state.style];
    return {
      app: 'reels-studio',
      version: 2,
      title: (captions[0] || '릴스').slice(0, 60),
      script: el.scriptInput.value.trim(),
      captions: captions,
      style: Object.assign({ preset: st.key, name: st.name, desc: st.desc }, st.props),
      template: state.template,
      hook: {
        badge: String(state.hook.badge || '').trim(),
        title: hookTextLines().join('\n'),
        highlightColor: state.hook.color
      },
      splitLabels: {
        left: String(state.splitLabels.left || '').trim(),
        right: String(state.splitLabels.right || '').trim()
      },
      timing: {
        captionDurationMs: state.cutMs || CUT_MS,
        hookDurationMs: state.hookMs,
        zoomPercent: state.zoomPct,
        speed: state.speed
      },
      mix: { bgmVolumeDb: -20, sfxCount: 14, outroSec: 4 },
      ratio: '9:16',
      resolution: { width: 1080, height: 1920 },
      captionDurationMs: state.cutMs || CUT_MS,
      clips: state.clips.map(function (c, i) {
        return { index: i, name: c.name, kind: c.kind, hasFile: c.kind === 'video' };
      }),
      engine: state.engine === 'pc' ? 'pc-capcut' : 'web-render',
      createdAt: new Date().toISOString()
    };
  }

  /* ── 작업 제출 ── */
  function setProgress(stateName, pct, label, chipClass) {
    el.jobProgress.hidden = false;
    el.progChip.className = 'chip ' + (chipClass || 'chip-run');
    el.progChip.textContent = stateName;
    if (pct === null || pct === undefined) {
      el.progBar.classList.add('indeterminate');
      el.progBar.style.width = '';
    } else {
      el.progBar.classList.remove('indeterminate');
      el.progBar.style.width = pct + '%';
    }
    if (label) el.progLabel.textContent = label;
  }
  function appendLog(line) {
    el.progLog.textContent += (el.progLog.textContent ? '\n' : '') + line;
    el.progLog.scrollTop = el.progLog.scrollHeight;
  }

  function downloadUrl(jobId) {
    var base = state.bridge.url.replace(/\/+$/, '');
    return base + '/api/jobs/' + encodeURIComponent(jobId) + '/download' +
      (state.bridge.token ? '?token=' + encodeURIComponent(state.bridge.token) : '');
  }

  function upsertJob(rec) {
    var i = -1;
    state.jobs.forEach(function (j, k) { if (j.jobId === rec.jobId) i = k; });
    if (i >= 0) state.jobs[i] = Object.assign({}, state.jobs[i], rec);
    else state.jobs.unshift(rec);
    if (state.jobs.length > 30) state.jobs.length = 30;
    save(LS.jobs, state.jobs);
    renderJobs();
  }

  async function submitJob() {
    var captions = getCaptions();
    if (!captions.length) {
      toast('컷별 자막을 한 줄 이상 적어 주세요');
      el.captionInput.focus();
      el.captionInput.scrollIntoView({ behavior: 'smooth', block: 'center' });
      return;
    }
    if (!state.bridge.url) { openModal(); return; }

    var spec = buildSpec(captions);
    var fd = new FormData();
    fd.append('spec', JSON.stringify(spec));
    state.clips.forEach(function (c) {
      if (c.kind === 'video' && c.file) fd.append('clips', c.file, c.name + '.mp4');
    });

    el.jobProgress.hidden = false;
    el.progLog.textContent = '';
    el.progResult.hidden = true;
    el.progVideo.removeAttribute('src');
    el.renderBtn.disabled = true;
    setProgress('요청 중', null, 'PC 브릿지에 클립과 자막을 보내고 있어요…');
    appendLog('POST ' + apiPath('/api/jobs'));
    appendLog('클립 ' + state.clips.filter(function (c) { return c.kind === 'video'; }).length + '개 · 자막 ' + captions.length + '컷 · 스타일 ' + STYLES[state.style].name);
    el.jobProgress.scrollIntoView({ behavior: 'smooth', block: 'center' });

    var created;
    try {
      created = await apiFetch('/api/jobs', { method: 'POST', body: fd }, 240000);
    } catch (e) {
      setProgress('실패', 0, friendlyError(e), 'chip-danger');
      appendLog('✕ ' + friendlyError(e));
      el.renderBtn.disabled = false;
      return;
    }

    var jobId = created && (created.id || created.job_id);
    if (!jobId) {
      setProgress('실패', 0, 'PC가 작업 번호를 주지 않았어요', 'chip-danger');
      el.renderBtn.disabled = false;
      return;
    }

    var rec = {
      jobId: jobId,
      title: captions[0].slice(0, 40),
      cuts: captions.length,
      style: STYLES[state.style].name,
      clips: state.clips.length,
      createdAt: new Date().toISOString(),
      status: 'running',
      bridgeUrl: state.bridge.url
    };
    upsertJob(rec);
    appendLog('작업 번호 ' + jobId + ' 접수');

    var logsSeen = 0;
    var fails = 0;
    var startedAt = Date.now();

    while (Date.now() - startedAt < 15 * 60 * 1000) {
      await sleep(1500);
      var info;
      try {
        info = await apiFetch('/api/jobs/' + encodeURIComponent(jobId), { method: 'GET' }, 20000);
        fails = 0;
      } catch (e) {
        fails++;
        appendLog('… 상태 확인 실패(' + fails + '): ' + friendlyError(e));
        if (fails >= 5) {
          setProgress('실패', 0, 'PC와 연결이 끊겼어요', 'chip-danger');
          upsertJob({ jobId: jobId, status: 'failed' });
          el.renderBtn.disabled = false;
          return;
        }
        continue;
      }

      var logs = (info && info.logs) || [];
      for (var i = logsSeen; i < logs.length; i++) appendLog(String(logs[i]));
      logsSeen = Math.max(logsSeen, logs.length);

      var st = (info && info.status) || 'running';
      var pct = typeof info.progress === 'number' ? Math.max(0, Math.min(100, info.progress)) : null;

      if (st === 'queued') setProgress('대기', pct === null ? 3 : pct, 'PC가 앞 작업을 끝내고 있어요…');
      else if (st === 'running') setProgress('진행 중', pct === null ? null : Math.max(4, pct), '캡컷이 편집하고 있어요…');
      else if (st === 'done') {
        if (info && info.hasOutput === false) {
          setProgress('검증 완료', 100, (info.note || '입력 검사만 마쳤어요. PC에 ffmpeg나 캡컷 어댑터가 필요해요.'), 'chip-warn');
          upsertJob({ jobId: jobId, status: 'done', note: info.note || '' });
          el.renderBtn.disabled = false;
          return;
        }
        setProgress('완료', 100, '릴스가 완성됐어요 · mp4로 받아 보세요', 'chip-ok');
        var url = downloadUrl(jobId);
        el.progResult.hidden = false;
        el.progVideo.src = url;
        el.progDownload.href = url;
        el.progDownload.setAttribute('download', 'reels-' + jobId.slice(0, 8) + '.mp4');
        upsertJob({ jobId: jobId, status: 'done', completedAt: new Date().toISOString() });
        el.renderBtn.disabled = false;
        toast('🎬 릴스 완성! mp4를 받아 보세요');
        return;
      } else if (st === 'failed') {
        setProgress('실패', 0, (info && info.error) || 'PC에서 작업이 실패했어요', 'chip-danger');
        upsertJob({ jobId: jobId, status: 'failed', error: (info && info.error) || '' });
        el.renderBtn.disabled = false;
        return;
      } else {
        setProgress(st, pct, '진행 상태를 기다리고 있어요…');
      }
    }
    setProgress('시간 초과', null, '15분이 지나 확인을 멈췄어요. 작업 내역에서 다시 확인해 주세요', 'chip-warn');
    el.renderBtn.disabled = false;
  }

  /* ── 작업 내역 ── */
  var STATUS_LABEL = { running: '진행 중', done: '완료', failed: '실패', queued: '대기' };
  var STATUS_CHIP = { running: 'chip-run', done: 'chip-ok', failed: 'chip-danger', queued: 'chip-muted' };

  function fmtWhen(iso) {
    try {
      var d = new Date(iso);
      var mm = ('0' + (d.getMonth() + 1)).slice(-2);
      var dd = ('0' + d.getDate()).slice(-2);
      var hh = ('0' + d.getHours()).slice(-2);
      var mi = ('0' + d.getMinutes()).slice(-2);
      return mm + '.' + dd + ' ' + hh + ':' + mi;
    } catch (e) { return ''; }
  }

  function renderJobs() {
    el.jobCount.textContent = state.jobs.length + '건';
    el.jobList.innerHTML = '';
    if (!state.jobs.length) {
      var empty = document.createElement('div');
      empty.className = 'job-empty';
      empty.innerHTML = '<span class="big">🎬</span>아직 만든 릴스가 없어요.<br>제작 탭에서 클립과 자막을 넣고 첫 릴스를 만들어 보세요.';
      el.jobList.appendChild(empty);
      return;
    }
    state.jobs.forEach(function (j) {
      var card = document.createElement('div');
      card.className = 'job';

      var top = document.createElement('div');
      top.className = 'job-top';
      var titleWrap = document.createElement('div');
      var t = document.createElement('p');
      t.className = 'job-title';
      t.textContent = j.title || '릴스 작업';
      titleWrap.appendChild(t);
      var chip = document.createElement('span');
      chip.className = 'chip ' + (STATUS_CHIP[j.status] || 'chip-muted');
      chip.textContent = STATUS_LABEL[j.status] || j.status;
      var del = document.createElement('button');
      del.className = 'job-remove';
      del.type = 'button';
      del.textContent = '✕';
      del.setAttribute('aria-label', '내역에서 지우기');
      del.addEventListener('click', function () {
        state.jobs = state.jobs.filter(function (x) { return x.jobId !== j.jobId; });
        save(LS.jobs, state.jobs);
        renderJobs();
        toast('내역에서 지웠어요 (PC의 mp4는 그대로예요)');
      });
      var right = document.createElement('div');
      right.className = 'row gap';
      right.appendChild(chip);
      right.appendChild(del);
      top.appendChild(titleWrap);
      top.appendChild(right);
      card.appendChild(top);

      var meta = document.createElement('div');
      meta.className = 'job-meta';
      [fmtWhen(j.createdAt), (j.cuts || 0) + '컷', j.style || '', (j.clips || 0) + '클립'].forEach(function (m) {
        if (!m) return;
        var s = document.createElement('span');
        s.textContent = m;
        meta.appendChild(s);
      });
      card.appendChild(meta);

      if (j.status === 'done' && j.note) {
        var note = document.createElement('p');
        note.className = 'hint';
        note.textContent = j.note;
        card.appendChild(note);
      }

      var actions = document.createElement('div');
      actions.className = 'job-actions';

      if (j.status === 'done' && j.note) {
        var againOnly = document.createElement('button');
        againOnly.className = 'btn btn-ghost';
        againOnly.type = 'button';
        againOnly.textContent = '다시 실행';
        againOnly.addEventListener('click', function () { rerun(j); });
        actions.appendChild(againOnly);
        card.appendChild(actions);
        el.jobList.appendChild(card);
        return;
      }

      if (j.status === 'done') {
        var dl = document.createElement('a');
        dl.className = 'btn btn-lavender';
        dl.href = j.bridgeUrl === state.bridge.url || !state.bridge.url ? downloadUrl(j.jobId)
          : j.bridgeUrl.replace(/\/+$/, '') + '/api/jobs/' + encodeURIComponent(j.jobId) + '/download?token=' + encodeURIComponent(state.bridge.token || '');
        dl.textContent = 'mp4 다운로드';
        dl.setAttribute('download', 'reels-' + String(j.jobId).slice(0, 8) + '.mp4');
        actions.appendChild(dl);
      }

      var again = document.createElement('button');
      again.className = 'btn btn-ghost';
      again.type = 'button';
      again.textContent = j.status === 'done' ? '한 번 더' : '다시 실행';
      again.addEventListener('click', function () { rerun(j); });
      actions.appendChild(again);
      card.appendChild(actions);

      el.jobList.appendChild(card);
    });
  }

  async function rerun(j) {
    if (!state.bridge.url || state.bridge.status !== 'on') {
      toast('PC 연결이 필요해요. PC 연결 탭에서 먼저 연결해 주세요');
      setTab('setup');
      return;
    }
    el.jobProgress.hidden = false;
    el.progLog.textContent = '';
    el.progResult.hidden = true;
    setProgress('재실행', null, '같은 클립·자막으로 다시 만들고 있어요…');
    try {
      var res = await apiFetch('/api/jobs/' + encodeURIComponent(j.jobId) + '/rerun', { method: 'POST' }, 60000);
      var newId = (res && (res.id || res.job_id)) || j.jobId;
      upsertJob({ jobId: newId, title: j.title, cuts: j.cuts, style: j.style, clips: j.clips, createdAt: new Date().toISOString(), status: 'running', bridgeUrl: state.bridge.url });
      setTab('studio');
      toast('다시 실행을 시작했어요 · 작업 ' + String(newId).slice(0, 8));
      pollExisting(newId);
    } catch (e) {
      setProgress('실패', 0, friendlyError(e), 'chip-danger');
      appendLog('✕ ' + friendlyError(e));
      setTab('studio');
    }
  }

  async function pollExisting(jobId) {
    var logsSeen = 0, startedAt = Date.now();
    while (Date.now() - startedAt < 15 * 60 * 1000) {
      await sleep(1500);
      var info;
      try { info = await apiFetch('/api/jobs/' + encodeURIComponent(jobId), { method: 'GET' }, 20000); }
      catch (e) { continue; }
      var logs = (info && info.logs) || [];
      for (var i = logsSeen; i < logs.length; i++) appendLog(String(logs[i]));
      logsSeen = Math.max(logsSeen, logs.length);
      var st = (info && info.status) || 'running';
      var pct = typeof info.progress === 'number' ? info.progress : null;
      if (st === 'done') {
        if (info && info.hasOutput === false) {
          setProgress('검증 완료', 100, info.note || '입력 검사만 마쳤어요', 'chip-warn');
          upsertJob({ jobId: jobId, status: 'done', note: info.note || '' });
          return;
        }
        setProgress('완료', 100, '릴스가 완성됐어요', 'chip-ok');
        var url = downloadUrl(jobId);
        el.progResult.hidden = false;
        el.progVideo.src = url;
        el.progDownload.href = url;
        upsertJob({ jobId: jobId, status: 'done' });
        return;
      }
      if (st === 'failed') {
        setProgress('실패', 0, (info && info.error) || '작업이 실패했어요', 'chip-danger');
        upsertJob({ jobId: jobId, status: 'failed' });
        return;
      }
      setProgress(st === 'queued' ? '대기' : '진행 중', pct, '캡컷이 편집하고 있어요…');
    }
  }

  /* ── 클로드코드 프롬프트 복사 ── */
  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text);
    }
    return new Promise(function (resolve, reject) {
      try {
        var ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        ta.setSelectionRange(0, text.length);
        document.execCommand('copy');
        document.body.removeChild(ta);
        resolve();
      } catch (e) { reject(e); }
    });
  }

  function bindCopyPrompt() {
    el.copyPrompt.addEventListener('click', function () {
      copyText(PROMPT).then(function () {
        el.copyPrompt.textContent = '✓ 복사됐어요';
        el.copyHint.textContent = '윈도우 PC 클로드코드에 붙여넣으면 브릿지 설치·실행까지 진행해요.';
        toast('클로드코드 프롬프트를 복사했어요');
        setTimeout(function () {
          el.copyPrompt.textContent = '📋 클로드코드 프롬프트 복사';
        }, 2600);
      }).catch(function () {
        el.copyHint.textContent = '자동 복사가 막혔어요. 아래 "프롬프트 미리 보기"를 열어 길게 눌러 복사해 주세요.';
        el.promptPreview.parentElement.open = true;
        el.promptPreview.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
    });
  }

  /* ── 초기화 ── */
  function bind() {
    $$('.tab').forEach(function (b) {
      b.addEventListener('click', function () { setTab(b.dataset.tab); });
    });

    el.addClipBtn.addEventListener('click', function () { el.clipInput.click(); });
    el.clipInput.addEventListener('change', function () {
      addFiles(el.clipInput.files);
      el.clipInput.value = '';
    });
    el.sampleBtn.addEventListener('click', addSampleClips);

    el.scriptInput.addEventListener('input', function () { saveDraft(); });
    el.captionInput.addEventListener('input', function () {
      el.cutCount.textContent = getCaptions().length + '컷';
      resetPreview(true);
      saveDraft();
    });
    el.scriptToCuts.addEventListener('click', splitScriptToCuts);
    el.scriptClear.addEventListener('click', function () {
      el.scriptInput.value = '';
      el.captionInput.value = '';
      el.cutCount.textContent = '0컷';
      state.preset = { treatment: '', purpose: '' };
      renderPresetChips();
      el.presetHint.textContent = '둘 다 누르면 대본과 자막이 한 번에 채워져요.';
      resetPreview(false);
      saveDraft();
      toast('대본과 자막을 비웠어요');
    });
    el.cutDur.addEventListener('click', function (ev) {
      var b = ev.target.closest('button[data-ms]');
      if (b) setCutMs(Number(b.dataset.ms));
    });

    el.templateList.addEventListener('click', function (ev) {
      var b = ev.target.closest('.tpl');
      if (b) setTemplate(b.dataset.template);
    });
    el.hookBadge.addEventListener('input', function () {
      state.hook.badge = el.hookBadge.value;
      paintHook();
      saveHook();
    });
    el.hookTitle.addEventListener('input', function () {
      state.hook.title = el.hookTitle.value;
      paintHook();
      saveHook();
    });
    el.hookColors.addEventListener('click', function (ev) {
      var b = ev.target.closest('.hl-chip');
      if (b) setHookColor(b.dataset.color);
    });
    el.splitLeft.addEventListener('input', function () {
      state.splitLabels.left = el.splitLeft.value;
      paintSplit();
      save(LS.split, state.splitLabels);
    });
    el.splitRight.addEventListener('input', function () {
      state.splitLabels.right = el.splitRight.value;
      paintSplit();
      save(LS.split, state.splitLabels);
    });
    el.paceZoom.addEventListener('click', function () {
      state.zoomPct = state.zoomPct > 100 ? 100 : ZOOM_PCT;
      paintPace();
      savePace();
    });
    el.paceSpeed.addEventListener('click', function () {
      state.speed = state.speed > 1.001 ? 1 : SPEED;
      paintPace();
      savePace();
    });
    el.paceHook.addEventListener('click', function () {
      state.hookMs = state.hookMs > 0 ? 0 : HOOK_MS;
      state.preview.elapsed = 0;
      paintPace();
      savePace();
      setTemplate(state.template);
    });

    el.presetList.addEventListener('click', function (ev) {
      var b = ev.target.closest('.preset');
      if (b) setStyle(b.dataset.style, true);
    });

    $$('.seg').forEach(function (b) {
      b.addEventListener('click', function () { setEngine(b.dataset.engine); });
    });

    el.playBtn.addEventListener('click', function () { setPlaying(!state.preview.playing); });
    el.restartBtn.addEventListener('click', function () {
      state.preview.elapsed = 0;
      resetPreview(false);
      toast('프리뷰를 처음으로 돌렸어요');
    });

    el.renderBtn.addEventListener('click', submitJob);
    el.dockPreview.addEventListener('click', function () {
      $('#previewCard').scrollIntoView({ behavior: 'smooth', block: 'start' });
      if (!state.preview.playing) setPlaying(true);
    });

    el.connPill.addEventListener('click', function () {
      setTab('setup');
      checkHealth(true).then(function (ok) { if (ok) toast('PC 브릿지 연결 확인됨'); });
    });

    el.bridgeUrl.value = state.bridge.url;
    el.bridgeToken.value = state.bridge.token;
    $('#saveBridge').addEventListener('click', function () {
      var url = normUrl(el.bridgeUrl.value);
      el.bridgeUrl.value = url;
      state.bridge.url = url;
      state.bridge.token = el.bridgeToken.value.trim();
      save(LS.url, url);
      save(LS.token, state.bridge.token);
      renderConn();
      toast(url ? '저장했어요 · 연결 테스트를 해 볼까요?' : '주소를 비웠어요');
      if (url) checkHealth(false);
    });
    $('#testBridge').addEventListener('click', function () {
      state.bridge.url = normUrl(el.bridgeUrl.value);
      state.bridge.token = el.bridgeToken.value.trim();
      save(LS.url, state.bridge.url);
      save(LS.token, state.bridge.token);
      checkHealth(false);
    });
    $('#toggleToken').addEventListener('click', function () {
      var show = el.bridgeToken.type === 'password';
      el.bridgeToken.type = show ? 'text' : 'password';
      this.textContent = show ? '숨기기' : '보기';
    });
    el.bridgeUrl.addEventListener('blur', function () {
      var v = normUrl(el.bridgeUrl.value);
      if (v !== el.bridgeUrl.value) el.bridgeUrl.value = v;
    });

    el.modal.addEventListener('click', function (ev) {
      if (ev.target === el.modal) closeModal();
    });
    $('#modalCancel').addEventListener('click', function () {
      closeModal();
      setTab('studio');
      toast('데모 모드예요. 프리뷰로 자막·스타일을 먼저 확인해 보세요');
      if (!getCaptions().length) addSampleClips();
      setPlaying(true);
    });
    $('#modalGo').addEventListener('click', function () {
      closeModal();
      setTab('setup');
      setTimeout(function () { el.bridgeUrl.focus(); }, 260);
    });

    bindCopyPrompt();
  }

  var draftTimer = null;
  function saveDraft() {
    clearTimeout(draftTimer);
    draftTimer = setTimeout(function () {
      save(LS.script, el.scriptInput.value);
      save(LS.captions, el.captionInput.value);
    }, 350);
  }

  function restore() {
    state.bridge.url = normUrl(load(LS.url, ''));
    state.bridge.token = load(LS.token, '');
    state.jobs = loadJSON(LS.jobs, []);
    state.engine = load(LS.engine, 'pc');
    state.style = STYLES[load(LS.style, 'ohora')] ? load(LS.style, 'ohora') : 'ohora';
    state.script = load(LS.script, '');
    state.cutMs = Number(load(LS.cutMs, String(CUT_MS))) || CUT_MS;
    state.template = TEMPLATES[load(LS.template, 'title_hook')] ? load(LS.template, 'title_hook') : 'title_hook';
    var hookSaved = loadJSON(LS.hook, null);
    if (hookSaved && typeof hookSaved === 'object') {
      state.hook = {
        badge: typeof hookSaved.badge === 'string' ? hookSaved.badge : DEMO_HOOK.badge,
        title: typeof hookSaved.title === 'string' ? hookSaved.title : DEMO_HOOK.title,
        color: hookSaved.color || DEMO_HOOK.color
      };
    }
    var splitSaved = loadJSON(LS.split, null);
    if (splitSaved && typeof splitSaved === 'object') {
      state.splitLabels = {
        left: typeof splitSaved.left === 'string' ? splitSaved.left : '시술 전',
        right: typeof splitSaved.right === 'string' ? splitSaved.right : '시술 후'
      };
    }
    var paceSaved = loadJSON(LS.pace, null);
    if (paceSaved && typeof paceSaved === 'object') {
      state.zoomPct = Number(paceSaved.zoom) || 0;
      if (state.zoomPct <= 0) state.zoomPct = 100;
      state.speed = Number(paceSaved.speed) || 1;
      state.hookMs = paceSaved.hookMs === 0 ? 0 : (Number(paceSaved.hookMs) || HOOK_MS);
    }
    var caps = load(LS.captions, '');

    var seen = load(LS.seen, '0') === '1';
    if (!seen) {
      el.scriptInput.value = DEMO_SCRIPT;
      el.captionInput.value = DEMO_CAPTIONS;
      addSampleClips();
      save(LS.seen, '1');
      setTimeout(function () { toast('샘플로 채워 뒀어요. 지우고 내 클립을 올리면 돼요'); }, 700);
    } else {
      el.scriptInput.value = state.script;
      el.captionInput.value = caps;
    }
    el.cutCount.textContent = getCaptions().length + '컷';
  }

  function registerSW() {
    if (!('serviceWorker' in navigator)) return;
    if (location.protocol !== 'https:' && location.hostname !== 'localhost' && location.hostname !== '127.0.0.1') return;
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('sw.js').catch(function () {});
    });
  }

  function init() {
    cache();
    el.promptPreview.textContent = PROMPT;
    restore();
    setEngine(state.engine);
    setStyle(state.style, false);
    paintCutDur();
    renderPresetChips();
    el.hookBadge.value = state.hook.badge || '';
    el.hookTitle.value = state.hook.title || '';
    setTemplate(state.template);
    paintPace();
    renderClips();
    paintCaption(false);
    renderConn();
    renderJobs();
    bind();
    startPreview();
    setPlaying(true);
    var hash = (location.hash || '').replace('#', '');
    if (hash === 'jobs' || hash === 'setup' || hash === 'studio') setTab(hash, false);
    else setTab('studio', false);
    if (state.bridge.url) checkHealth(true);
    registerSW();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
