import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { mkdir, mkdtemp, rm, stat, writeFile } from 'node:fs/promises';
import http from 'node:http';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';

const scriptDir = dirname(fileURLToPath(import.meta.url));
const webRoot = resolve(scriptDir, '..');
const repoRoot = resolve(webRoot, '..');
const outDir = resolve(repoRoot, 'outputs', 'launch_media', 'videos');
const viteBin = resolve(webRoot, 'node_modules', 'vite', 'bin', 'vite.js');

const webPort = Number(process.env.DEMO_REC_WEB_PORT || '4195');
const serverPort = Number(process.env.DEMO_REC_SERVER_PORT || '4196');
const debugPort = Number(process.env.DEMO_REC_DEBUG_PORT || '9235');

const webOrigin = `http://127.0.0.1:${webPort}`;
const serverOrigin = `http://127.0.0.1:${serverPort}`;
const apiOrigin = 'http://api.wasel.test';

const WIDTH = 1280;
const HEIGHT = 720;
const FPS = 25;
const FRAME_MS = 1000 / FPS;

function browserCandidates() {
  return [
    process.env.EDGE_PATH,
    process.env.CHROME_PATH,
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    '/usr/bin/microsoft-edge',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
    '/usr/bin/google-chrome',
  ].filter(Boolean);
}

function findBrowser() {
  const executable = browserCandidates().find((candidate) => existsSync(candidate));
  if (!executable) {
    throw new Error('No Edge or Chromium executable found. Set EDGE_PATH to record demos.');
  }
  return executable;
}

async function waitForFetch(url, options = {}, attempts = 80) {
  let lastError;
  for (let attempt = 0; attempt < attempts; attempt += 1) {
    try {
      const response = await fetch(url, options);
      if (response.ok) return response;
      lastError = new Error(`Unexpected response ${response.status} from ${url}`);
    } catch (error) {
      lastError = error;
    }
    await delay(150);
  }
  throw lastError || new Error(`Timed out waiting for ${url}`);
}

function startVite() {
  const child = spawn(
    process.execPath,
    [viteBin, '--host', '127.0.0.1', '--port', String(webPort), '--strictPort'],
    {
      cwd: webRoot,
      env: { ...process.env, VITE_API_BASE_URL: apiOrigin },
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
    },
  );
  let output = '';
  child.stdout.on('data', (chunk) => { output += chunk.toString(); });
  child.stderr.on('data', (chunk) => { output += chunk.toString(); });
  return { child, output: () => output };
}

function connectCdp(webSocketUrl) {
  const socket = new WebSocket(webSocketUrl);
  const pending = new Map();
  const listeners = new Map();
  let nextId = 0;

  socket.addEventListener('message', (event) => {
    const message = JSON.parse(String(event.data));
    if (message.id) {
      const request = pending.get(message.id);
      if (!request) return;
      pending.delete(message.id);
      clearTimeout(request.timer);
      if (message.error) request.reject(new Error(`${request.method}: ${message.error.message}`));
      else request.resolve(message.result);
      return;
    }
    for (const listener of listeners.get(message.method) ?? []) listener(message.params);
  });
  socket.addEventListener('close', () => {
    for (const request of pending.values()) {
      clearTimeout(request.timer);
      request.reject(new Error(`Browser connection closed during ${request.method}`));
    }
    pending.clear();
  });

  return {
    ready: new Promise((resolve, reject) => {
      socket.addEventListener('open', resolve, { once: true });
      socket.addEventListener('error', () => reject(new Error('Could not connect to browser debugging socket')), { once: true });
    }),
    send(method, params = {}, timeoutMs = 120000) {
      const id = ++nextId;
      return new Promise((resolve, reject) => {
        const timer = setTimeout(() => {
          pending.delete(id);
          reject(new Error(`Browser command timed out: ${method}`));
        }, timeoutMs);
        pending.set(id, { resolve, reject, timer, method });
        socket.send(JSON.stringify({ id, method, params }));
      });
    },
    on(method, listener) {
      const current = listeners.get(method) ?? [];
      current.push(listener);
      listeners.set(method, current);
    },
    close() {
      socket.close();
    },
  };
}

/* ── Encoder HTML served to second Edge tab ──────────────────────────────── */

const encoderHtml = `<!DOCTYPE html>
<html lang="fr">
<head><meta charset="utf-8"><title>Encoder</title></head>
<body style="margin:0;background:#000">
<canvas id="c" width="${WIDTH}" height="${HEIGHT}"></canvas>
<script>
window.encodeTimeline = async function(outName) {
  const canvas = document.getElementById('c');
  const ctx = canvas.getContext('2d', { alpha: false });

  const candidates = [
    'video/mp4;codecs=avc1.42E01E',
    'video/mp4;codecs=avc1.4d002a',
    'video/mp4',
    'video/webm;codecs=vp9',
    'video/webm;codecs=vp8',
    'video/webm'
  ];
  const mimeType = candidates.find((t) => MediaRecorder.isTypeSupported(t)) || '';
  if (!mimeType) {
    throw new Error('No supported MediaRecorder video mimeType found');
  }
  const ext = mimeType.startsWith('video/mp4') ? 'mp4' : 'webm';

  const timeline = await (await fetch('/timeline')).json();
  if (!timeline.length) throw new Error('Empty timeline');

  // Preload unique JPEG frame buffers as ImageBitmaps in batches
  const uniqueIds = [...new Set(timeline.map((item) => item.id))];
  const bitmaps = new Map();
  const batchSize = 20;
  for (let i = 0; i < uniqueIds.length; i += batchSize) {
    const chunk = uniqueIds.slice(i, i + batchSize);
    await Promise.all(chunk.map(async (id) => {
      const blob = await (await fetch('/frame/' + id)).blob();
      bitmaps.set(id, await createImageBitmap(blob));
    }));
  }

  // Draw initial frame before starting captureStream
  ctx.drawImage(bitmaps.get(timeline[0].id), 0, 0, ${WIDTH}, ${HEIGHT});

  const stream = canvas.captureStream(${FPS});
  const recorder = new MediaRecorder(stream, {
    mimeType,
    videoBitsPerSecond: 6000000
  });
  const chunks = [];
  recorder.ondataavailable = (ev) => {
    if (ev.data && ev.data.size > 0) chunks.push(ev.data);
  };
  const stopped = new Promise((resolve) => {
    recorder.onstop = resolve;
  });

  // Compute cumulative timeline end times
  let totalMs = 0;
  const schedule = timeline.map((item) => {
    const start = totalMs;
    totalMs += item.holdMs;
    return { id: item.id, start, end: totalMs };
  });

  recorder.start(250);
  const startedAt = performance.now();
  let idx = 0;

  await new Promise((resolve) => {
    const tickMs = ${FRAME_MS};
    const timer = setInterval(() => {
      const elapsed = performance.now() - startedAt;
      while (idx < schedule.length - 1 && elapsed >= schedule[idx].end) {
        idx += 1;
      }
      const bmp = bitmaps.get(schedule[idx].id);
      if (bmp) ctx.drawImage(bmp, 0, 0, ${WIDTH}, ${HEIGHT});
      if (elapsed >= totalMs) {
        clearInterval(timer);
        resolve();
      }
    }, tickMs);
  });

  recorder.stop();
  await stopped;
  for (const bmp of bitmaps.values()) bmp.close();

  const videoBlob = new Blob(chunks, { type: mimeType });
  const uploadRes = await fetch('/save?name=' + encodeURIComponent(outName) + '&ext=' + encodeURIComponent(ext), {
    method: 'POST',
    headers: { 'Content-Type': mimeType },
    body: videoBlob
  });
  const saved = await uploadRes.json();
  return {
    ok: true,
    mimeType,
    ext,
    bytes: saved.bytes,
    path: saved.path,
    durationSec: Number((totalMs / 1000).toFixed(2)),
    uniqueFrames: uniqueIds.length,
    timelineSteps: timeline.length
  };
};
</script>
</body>
</html>`;

/* ── Realistic Demo Dataset (Algerian Private School, FR) ────────────────── */

function createDemoState() {
  const schoolId = '00786596-b40a-4078-b3d4-8041e617b957';
  const schoolName = 'Groupe Scolaire Privé El-Amel — Hydra';

  const users = {
    principal: {
      id: 'user-director-1',
      full_name: 'Nora Benali',
      email: 'director@demo.educonnect.dz',
      school_id: schoolId,
      role: 'principal',
      roles: ['principal'],
      is_demo: true,
    },
    teacher: {
      id: 'user-teacher-math',
      full_name: 'Amina Rahmani',
      email: 'teacher.math@demo.educonnect.dz',
      school_id: schoolId,
      role: 'teacher',
      roles: ['teacher'],
      is_demo: true,
    },
    parent: {
      id: 'user-parent-nadia',
      full_name: 'Nadia Benali',
      email: 'parent.nadia@demo.educonnect.dz',
      school_id: schoolId,
      role: 'parent',
      roles: ['parent'],
      is_demo: true,
    },
  };

  const teachers = [
    { id: 'user-teacher-math', full_name: 'Amina Rahmani', email: 'teacher.math@demo.educonnect.dz', role: 'teacher' },
    { id: 'user-teacher-fr', full_name: 'Yacine Mansouri', email: 'teacher.french@demo.educonnect.dz', role: 'teacher' },
    { id: 'user-teacher-sci', full_name: 'Samira Khelifi', email: 'teacher.science@demo.educonnect.dz', role: 'teacher' },
    { id: 'user-teacher-eng', full_name: 'Karim Zerrouki', email: 'teacher.english@demo.educonnect.dz', role: 'teacher' },
  ];

  const students = [
    { id: 'stu-1', school_id: schoolId, student_id: 'DEMO-001', full_name: 'Amina Benali', created_at: '2026-09-01T08:00:00Z' },
    { id: 'stu-2', school_id: schoolId, student_id: 'DEMO-002', full_name: 'Yacine Khaldi', created_at: '2026-09-01T08:00:00Z' },
    { id: 'stu-3', school_id: schoolId, student_id: 'DEMO-003', full_name: 'Sami Merabet', created_at: '2026-09-01T08:00:00Z' },
    { id: 'stu-4', school_id: schoolId, student_id: 'DEMO-004', full_name: 'Lina Haddad', created_at: '2026-09-01T08:00:00Z' },
    { id: 'stu-5', school_id: schoolId, student_id: 'DEMO-005', full_name: 'Rayan Taleb', created_at: '2026-09-01T08:00:00Z' },
    { id: 'stu-6', school_id: schoolId, student_id: 'DEMO-006', full_name: 'Ines Bouzid', created_at: '2026-09-01T08:00:00Z' },
  ];

  const yacineBrother = { id: 'stu-7', school_id: schoolId, student_id: 'DEMO-007', full_name: 'Yacine Benali', created_at: '2026-09-01T08:00:00Z' };

  const classes = [
    {
      id: 'cls-3am-a',
      school_id: schoolId,
      name: '3AM - Groupe A',
      subject: 'Mathématiques',
      join_code: 'DEMO3A',
      academic_year: '2026-2027',
      created_at: '2026-09-01T08:00:00Z',
      teachers,
      members: students,
    },
    {
      id: 'cls-2am-b',
      school_id: schoolId,
      name: '2AM - Groupe B',
      subject: 'Mathématiques',
      join_code: 'DEMO2B',
      academic_year: '2026-2027',
      created_at: '2026-09-01T08:00:00Z',
      teachers: teachers.slice(0, 3),
      members: [yacineBrother, students[1], students[3], students[4]],
    },
    {
      id: 'cls-1as-s',
      school_id: schoolId,
      name: '1AS - Sciences',
      subject: 'Sciences & Maths',
      join_code: 'DEMO1S',
      academic_year: '2026-2027',
      created_at: '2026-09-01T08:00:00Z',
      teachers,
      members: students.slice(1, 6),
    },
  ];

  const courses = [
    { id: 'crs-math', name: 'Mathématiques', school_id: schoolId, coefficient: 4, created_at: '2026-09-01T08:00:00Z' },
    { id: 'crs-phys', name: 'Physique-Chimie', school_id: schoolId, coefficient: 3, created_at: '2026-09-01T08:00:00Z' },
    { id: 'crs-fr', name: 'Français', school_id: schoolId, coefficient: 3, created_at: '2026-09-01T08:00:00Z' },
    { id: 'crs-ar', name: 'Langue Arabe', school_id: schoolId, coefficient: 4, created_at: '2026-09-01T08:00:00Z' },
    { id: 'crs-sci', name: 'Sciences Naturelles', school_id: schoolId, coefficient: 3, created_at: '2026-09-01T08:00:00Z' },
    { id: 'crs-eng', name: 'Anglais', school_id: schoolId, coefficient: 2, created_at: '2026-09-01T08:00:00Z' },
  ];

  const semesters = [
    {
      id: 'sem-1',
      name: '1er Trimestre 2026/2027',
      academic_year: '2026-2027',
      start_date: '2026-09-20',
      end_date: '2026-12-17',
      is_active: true,
      school_id: schoolId,
    },
    {
      id: 'sem-2',
      name: '2e Trimestre 2026/2027',
      academic_year: '2026-2027',
      start_date: '2027-01-03',
      end_date: '2027-03-18',
      is_active: false,
      school_id: schoolId,
    },
    {
      id: 'sem-3',
      name: '3e Trimestre 2026/2027',
      academic_year: '2026-2027',
      start_date: '2027-04-04',
      end_date: '2027-06-17',
      is_active: false,
      school_id: schoolId,
    },
  ];

  const classCourses = [
    { class_id: 'cls-3am-a', course_id: 'crs-math', teacher_id: 'user-teacher-math', coefficient: 4, course_name: 'Mathématiques', teacher_name: 'Amina Rahmani' },
    { class_id: 'cls-3am-a', course_id: 'crs-phys', teacher_id: 'user-teacher-sci', coefficient: 3, course_name: 'Physique-Chimie', teacher_name: 'Samira Khelifi' },
    { class_id: 'cls-3am-a', course_id: 'crs-fr', teacher_id: 'user-teacher-fr', coefficient: 3, course_name: 'Français', teacher_name: 'Yacine Mansouri' },
    { class_id: 'cls-3am-a', course_id: 'crs-ar', teacher_id: 'user-teacher-fr', coefficient: 4, course_name: 'Langue Arabe', teacher_name: 'Yacine Mansouri' },
    { class_id: 'cls-3am-a', course_id: 'crs-sci', teacher_id: 'user-teacher-sci', coefficient: 3, course_name: 'Sciences Naturelles', teacher_name: 'Samira Khelifi' },
    { class_id: 'cls-3am-a', course_id: 'crs-eng', teacher_id: 'user-teacher-eng', coefficient: 2, course_name: 'Anglais', teacher_name: 'Karim Zerrouki' },
  ];

  // Algerian week: 6=Dim, 0=Lun, 1=Mar, 2=Mer, 3=Jeu
  const scheduleSlots3am = [
    {
      id: 'slot-1',
      school_id: schoolId,
      class_id: 'cls-3am-a',
      class_name: '3AM - Groupe A',
      course_id: 'crs-math',
      course_name: 'Mathématiques',
      teacher_id: 'user-teacher-math',
      teacher_name: 'Amina Rahmani',
      semester_id: 'sem-1',
      semester_name: '1er Trimestre 2026/2027',
      day_of_week: 6,
      day_name: 'Dimanche',
      start_time: '08:00',
      end_time: '09:30',
      room: 'Salle 104',
      color: 'teal',
      cancellations: [],
    },
    {
      id: 'slot-2',
      school_id: schoolId,
      class_id: 'cls-3am-a',
      class_name: '3AM - Groupe A',
      course_id: 'crs-ar',
      course_name: 'Langue Arabe',
      teacher_id: 'user-teacher-fr',
      teacher_name: 'Yacine Mansouri',
      semester_id: 'sem-1',
      semester_name: '1er Trimestre 2026/2027',
      day_of_week: 6,
      day_name: 'Dimanche',
      start_time: '10:00',
      end_time: '11:30',
      room: 'Salle 104',
      color: 'amber',
      cancellations: [],
    },
    {
      id: 'slot-3',
      school_id: schoolId,
      class_id: 'cls-3am-a',
      class_name: '3AM - Groupe A',
      course_id: 'crs-phys',
      course_name: 'Physique-Chimie',
      teacher_id: 'user-teacher-sci',
      teacher_name: 'Samira Khelifi',
      semester_id: 'sem-1',
      semester_name: '1er Trimestre 2026/2027',
      day_of_week: 0,
      day_name: 'Lundi',
      start_time: '08:30',
      end_time: '10:00',
      room: 'Labo Sciences',
      color: 'indigo',
      cancellations: [],
    },
    {
      id: 'slot-4',
      school_id: schoolId,
      class_id: 'cls-3am-a',
      class_name: '3AM - Groupe A',
      course_id: 'crs-fr',
      course_name: 'Français',
      teacher_id: 'user-teacher-fr',
      teacher_name: 'Yacine Mansouri',
      semester_id: 'sem-1',
      semester_name: '1er Trimestre 2026/2027',
      day_of_week: 0,
      day_name: 'Lundi',
      start_time: '13:30',
      end_time: '15:00',
      room: 'Salle 104',
      color: 'rose',
      cancellations: [],
    },
    {
      id: 'slot-5',
      school_id: schoolId,
      class_id: 'cls-3am-a',
      class_name: '3AM - Groupe A',
      course_id: 'crs-math',
      course_name: 'Mathématiques',
      teacher_id: 'user-teacher-math',
      teacher_name: 'Amina Rahmani',
      semester_id: 'sem-1',
      semester_name: '1er Trimestre 2026/2027',
      day_of_week: 1,
      day_name: 'Mardi',
      start_time: '08:00',
      end_time: '09:30',
      room: 'Salle 104',
      color: 'teal',
      cancellations: [
        {
          id: 'canc-1',
          slot_id: 'slot-5',
          cancelled_date: '2026-11-24',
          reason: 'Formation pédagogique — séance reportée',
          replacement_date: '2026-11-26',
          replacement_start_time: '14:00',
          replacement_end_time: '15:30',
          replacement_room: 'Salle 108',
          cancelled_by: 'user-director-1',
          created_at: '2026-11-22T09:00:00Z',
        },
      ],
    },
    {
      id: 'slot-6',
      school_id: schoolId,
      class_id: 'cls-3am-a',
      class_name: '3AM - Groupe A',
      course_id: 'crs-sci',
      course_name: 'Sciences Naturelles',
      teacher_id: 'user-teacher-sci',
      teacher_name: 'Samira Khelifi',
      semester_id: 'sem-1',
      semester_name: '1er Trimestre 2026/2027',
      day_of_week: 1,
      day_name: 'Mardi',
      start_time: '10:30',
      end_time: '12:00',
      room: 'Labo Bio',
      color: 'emerald',
      cancellations: [],
    },
    {
      id: 'slot-7',
      school_id: schoolId,
      class_id: 'cls-3am-a',
      class_name: '3AM - Groupe A',
      course_id: 'crs-eng',
      course_name: 'Anglais',
      teacher_id: 'user-teacher-eng',
      teacher_name: 'Karim Zerrouki',
      semester_id: 'sem-1',
      semester_name: '1er Trimestre 2026/2027',
      day_of_week: 2,
      day_name: 'Mercredi',
      start_time: '09:00',
      end_time: '10:30',
      room: 'Salle Langues',
      color: 'sky',
      cancellations: [],
    },
    {
      id: 'slot-8',
      school_id: schoolId,
      class_id: 'cls-3am-a',
      class_name: '3AM - Groupe A',
      course_id: 'crs-math',
      course_name: 'Mathématiques',
      teacher_id: 'user-teacher-math',
      teacher_name: 'Amina Rahmani',
      semester_id: 'sem-1',
      semester_name: '1er Trimestre 2026/2027',
      day_of_week: 3,
      day_name: 'Jeudi',
      start_time: '08:00',
      end_time: '09:30',
      room: 'Salle 104',
      color: 'teal',
      cancellations: [],
    },
    {
      id: 'slot-9',
      school_id: schoolId,
      class_id: 'cls-3am-a',
      class_name: '3AM - Groupe A',
      course_id: 'crs-fr',
      course_name: 'Français',
      teacher_id: 'user-teacher-fr',
      teacher_name: 'Yacine Mansouri',
      semester_id: 'sem-1',
      semester_name: '1er Trimestre 2026/2027',
      day_of_week: 3,
      day_name: 'Jeudi',
      start_time: '10:00',
      end_time: '11:30',
      room: 'Salle 104',
      color: 'rose',
      cancellations: [],
    },
  ];

  const teacherMySchedule = [
    ...scheduleSlots3am.filter((s) => s.teacher_id === 'user-teacher-math'),
    {
      id: 'slot-t-2am-1',
      school_id: schoolId,
      class_id: 'cls-2am-b',
      class_name: '2AM - Groupe B',
      course_id: 'crs-math',
      course_name: 'Mathématiques',
      teacher_id: 'user-teacher-math',
      teacher_name: 'Amina Rahmani',
      semester_id: 'sem-1',
      semester_name: '1er Trimestre 2026/2027',
      day_of_week: 0,
      day_name: 'Lundi',
      start_time: '10:15',
      end_time: '11:45',
      room: 'Salle 202',
      color: 'violet',
      cancellations: [],
    },
    {
      id: 'slot-t-1as-1',
      school_id: schoolId,
      class_id: 'cls-1as-s',
      class_name: '1AS - Sciences',
      course_id: 'crs-math',
      course_name: 'Mathématiques',
      teacher_id: 'user-teacher-math',
      teacher_name: 'Amina Rahmani',
      semester_id: 'sem-1',
      semester_name: '1er Trimestre 2026/2027',
      day_of_week: 2,
      day_name: 'Mercredi',
      start_time: '10:30',
      end_time: '12:00',
      room: 'Salle 301',
      color: 'cyan',
      cancellations: [],
    },
  ];

  const grades3am = [
    { id: 'grd-1', class_id: 'cls-3am-a', student_id: 'stu-1', student_name: 'Amina Benali', course_id: 'crs-math', subject: 'Mathématiques', score: 17.5, max_score: 20, coefficient: 4, normalized_score: 17.5, is_approved: true, date: '2026-11-23', comment: 'Excellent raisonnement en algèbre' },
    { id: 'grd-2', class_id: 'cls-3am-a', student_id: 'stu-2', student_name: 'Yacine Khaldi', course_id: 'crs-math', subject: 'Mathématiques', score: 14.5, max_score: 20, coefficient: 4, normalized_score: 14.5, is_approved: true, date: '2026-11-23', comment: 'Bon devoir surveillé' },
    { id: 'grd-3', class_id: 'cls-3am-a', student_id: 'stu-3', student_name: 'Sami Merabet', course_id: 'crs-math', subject: 'Mathématiques', score: 12.0, max_score: 20, coefficient: 4, normalized_score: 12.0, is_approved: false, date: '2026-11-25', comment: 'À consolider sur les fractions' },
    { id: 'grd-4', class_id: 'cls-3am-a', student_id: 'stu-4', student_name: 'Lina Haddad', course_id: 'crs-math', subject: 'Mathématiques', score: 16.0, max_score: 20, coefficient: 4, normalized_score: 16.0, is_approved: true, date: '2026-11-22', comment: 'Travail régulier' },
    { id: 'grd-5', class_id: 'cls-3am-a', student_id: 'stu-5', student_name: 'Rayan Taleb', course_id: 'crs-math', subject: 'Mathématiques', score: 15.0, max_score: 20, coefficient: 4, normalized_score: 15.0, is_approved: false, date: '2026-11-25', comment: 'Participation active' },
  ];

  const parentGradesAmina = [
    { id: 'pg-1', class_id: 'cls-3am-a', student_id: 'stu-1', student_name: 'Amina Benali', course_id: 'crs-math', subject: 'Mathématiques', score: 17.5, max_score: 20, coefficient: 4, normalized_score: 17.5, is_approved: true, date: '2026-11-23', comment: 'Excellent raisonnement' },
    { id: 'pg-2', class_id: 'cls-3am-a', student_id: 'stu-1', student_name: 'Amina Benali', course_id: 'crs-phys', subject: 'Physique-Chimie', score: 16.5, max_score: 20, coefficient: 3, normalized_score: 16.5, is_approved: true, date: '2026-11-18', comment: 'Très bon TP' },
    { id: 'pg-3', class_id: 'cls-3am-a', student_id: 'stu-1', student_name: 'Amina Benali', course_id: 'crs-fr', subject: 'Français', score: 15.5, max_score: 20, coefficient: 3, normalized_score: 15.5, is_approved: true, date: '2026-11-12', comment: 'Expression écrite fluide' },
    { id: 'pg-4', class_id: 'cls-3am-a', student_id: 'stu-1', student_name: 'Amina Benali', course_id: 'crs-ar', subject: 'Langue Arabe', score: 17.0, max_score: 20, coefficient: 4, normalized_score: 17.0, is_approved: true, date: '2026-11-05', comment: 'Très bien' },
    { id: 'pg-5', class_id: 'cls-3am-a', student_id: 'stu-1', student_name: 'Amina Benali', course_id: 'crs-sci', subject: 'Sciences Naturelles', score: 16.0, max_score: 20, coefficient: 3, normalized_score: 16.0, is_approved: true, date: '2026-10-27', comment: 'Bonne maîtrise' },
    { id: 'pg-6', class_id: 'cls-3am-a', student_id: 'stu-1', student_name: 'Amina Benali', course_id: 'crs-eng', subject: 'Anglais', score: 16.8, max_score: 20, coefficient: 2, normalized_score: 16.8, is_approved: true, date: '2026-10-19', comment: 'Très bonne participation orale' },
  ];

  const homeworkList = [
    {
      id: 'hw-1',
      class_id: 'cls-3am-a',
      kind: 'homework',
      course_id: 'crs-math',
      subject: 'Mathématiques',
      lesson_content: 'Théorème de Thalès et propriétés des triangles semblables',
      homework_content: 'Résoudre les exercices 4, 5 et 7 page 118 sur le cahier d’exercices.',
      due_date: '2026-12-01T12:00:00Z',
      created_at: '2026-11-26T10:00:00Z',
      created_by: 'user-teacher-math',
    },
    {
      id: 'hw-2',
      class_id: 'cls-3am-a',
      kind: 'assignment',
      course_id: 'crs-phys',
      subject: 'Physique-Chimie',
      lesson_content: 'Réactions chimiques et conservation de la masse',
      homework_content: 'Rédiger le compte-rendu du TP n°3 et équilibrer les 6 équations proposées.',
      due_date: '2026-12-04T12:00:00Z',
      created_at: '2026-11-25T14:00:00Z',
      created_by: 'user-teacher-sci',
    },
    {
      id: 'hw-3',
      class_id: 'cls-3am-a',
      kind: 'homework',
      course_id: 'crs-fr',
      subject: 'Français',
      lesson_content: 'Le récit historique et les temps du passé',
      homework_content: 'Préparer un paragraphe argumenté de 12 lignes sur le thème étudié en classe.',
      due_date: '2026-12-06T12:00:00Z',
      created_at: '2026-11-24T11:00:00Z',
      created_by: 'user-teacher-fr',
    },
    {
      id: 'hw-past',
      class_id: 'cls-3am-a',
      kind: 'homework',
      course_id: 'crs-math',
      subject: 'Mathématiques',
      lesson_content: 'Calcul littéral et identités remarquables',
      homework_content: 'Fiche de révision n°2 — développements et factorisations.',
      due_date: '2026-11-14T12:00:00Z',
      created_at: '2026-11-10T09:00:00Z',
      created_by: 'user-teacher-math',
    },
  ];

  const examsList = [
    {
      id: 'ex-1',
      class_id: 'cls-3am-a',
      course_id: 'crs-math',
      course_name: 'Mathématiques',
      exam_date: '2026-12-06',
      start_time: '08:30',
      end_time: '10:30',
      room: 'Salle 104',
      description: 'Composition du 1er Trimestre : Thalès, calcul littéral et problèmes géométriques.',
      created_at: '2026-11-20T08:00:00Z',
    },
    {
      id: 'ex-2',
      class_id: 'cls-3am-a',
      course_id: 'crs-phys',
      course_name: 'Physique-Chimie',
      exam_date: '2026-12-08',
      start_time: '10:00',
      end_time: '11:30',
      room: 'Labo Sciences',
      description: 'Évaluation trimestrielle — chapitres 1 à 4. Calculatrice simple autorisée.',
      created_at: '2026-11-21T09:00:00Z',
    },
    {
      id: 'ex-3',
      class_id: 'cls-3am-a',
      course_id: 'crs-fr',
      course_name: 'Français',
      exam_date: '2026-12-10',
      start_time: '08:30',
      end_time: '10:30',
      room: 'Salle 104',
      description: 'Compréhension de texte et production écrite.',
      created_at: '2026-11-21T10:00:00Z',
    },
    {
      id: 'ex-past',
      class_id: 'cls-3am-a',
      course_id: 'crs-ar',
      course_name: 'Langue Arabe',
      exam_date: '2026-11-10',
      start_time: '09:00',
      end_time: '10:30',
      room: 'Salle 104',
      description: 'Devoir surveillé n°1 — Analyse de texte.',
      created_at: '2026-11-02T09:00:00Z',
    },
  ];

  const reportCardAmina = {
    school_name: schoolName,
    class_name: '3AM - Groupe A',
    semester_name: '1er Trimestre 2026/2027',
    period_start: '2026-09-20',
    period_end: '2026-12-17',
    student_id: 'stu-1',
    student_name: 'Amina Benali',
    student_number: 'DEMO-001',
    subjects: [
      { key: 'math', subject: 'Mathématiques', coefficient: 4, average: 17.50, grades_count: 3, class_average: 13.85 },
      { key: 'ar', subject: 'Langue Arabe', coefficient: 4, average: 17.00, grades_count: 3, class_average: 14.20 },
      { key: 'phys', subject: 'Physique-Chimie', coefficient: 3, average: 16.50, grades_count: 2, class_average: 13.40 },
      { key: 'sci', subject: 'Sciences Naturelles', coefficient: 3, average: 16.00, grades_count: 2, class_average: 14.10 },
      { key: 'fr', subject: 'Français', coefficient: 3, average: 15.50, grades_count: 2, class_average: 13.75 },
      { key: 'eng', subject: 'Anglais', coefficient: 2, average: 16.80, grades_count: 2, class_average: 14.60 },
    ],
    overall_average: 16.62,
    rank: 1,
    class_size: 26,
    class_average: 13.95,
    attendance: { absences: 1, justified_absences: 1, lates: 0 },
    mention: 'felicitations',
    verify_code: 'WASEL-ELAMEL-2026-T1-001',
  };

  const reportCardPreviews = [
    reportCardAmina,
    { ...reportCardAmina, student_id: 'stu-2', student_name: 'Yacine Khaldi', student_number: 'DEMO-002', overall_average: 14.90, rank: 4, mention: 'encouragements', verify_code: 'WASEL-ELAMEL-2026-T1-002' },
    { ...reportCardAmina, student_id: 'stu-3', student_name: 'Sami Merabet', student_number: 'DEMO-003', overall_average: 12.65, rank: 14, mention: null, verify_code: 'WASEL-ELAMEL-2026-T1-003' },
    { ...reportCardAmina, student_id: 'stu-4', student_name: 'Lina Haddad', student_number: 'DEMO-004', overall_average: 15.85, rank: 2, mention: 'tableau_honneur', verify_code: 'WASEL-ELAMEL-2026-T1-004' },
  ];

  const inv1 = {
    id: 'inv-1',
    student_id: 'stu-1',
    label: '1er Trimestre 2026/2027 — Écolage & Cantine',
    amount_due: 45000,
    amount_paid: 45000,
    remaining: 0,
    status: 'paid',
    due_date: '2026-10-15',
    days_overdue: 0,
    last_reminded_at: null,
    reminder_count: 0,
    created_at: '2026-09-15T09:00:00Z',
    payments: [
      {
        id: 'pay-1',
        amount: 45000,
        payment_method: 'ccp',
        receipt_number: 'REC-2026-0418',
        notes: 'Règlement complet CCP / BaridiMob validé',
        paid_at: '2026-10-10T10:25:00Z',
      },
    ],
  };

  const inv2 = {
    id: 'inv-2',
    student_id: 'stu-1',
    label: 'Transport scolaire — Trimestre 1',
    amount_due: 18000,
    amount_paid: 10000,
    remaining: 8000,
    status: 'partial',
    due_date: '2026-12-05',
    days_overdue: 0,
    last_reminded_at: null,
    reminder_count: 0,
    created_at: '2026-10-01T09:00:00Z',
    payments: [
      {
        id: 'pay-2',
        amount: 10000,
        payment_method: 'cash',
        receipt_number: 'REC-2026-0512',
        notes: 'Acompte versé au secrétariat',
        paid_at: '2026-10-20T14:15:00Z',
      },
    ],
  };

  const ledgerInvoices = [
    { ...inv1, student_name: 'Amina Benali', student_code: 'DEMO-001', student_archived: false, classes: [{ id: 'cls-3am-a', name: '3AM - Groupe A' }], parents_linked: 1 },
    {
      id: 'inv-3',
      student_id: 'stu-2',
      student_name: 'Yacine Khaldi',
      student_code: 'DEMO-002',
      student_archived: false,
      classes: [{ id: 'cls-3am-a', name: '3AM - Groupe A' }],
      parents_linked: 1,
      label: '1er Trimestre 2026/2027 — Écolage',
      amount_due: 38000,
      amount_paid: 20000,
      remaining: 18000,
      status: 'partial',
      due_date: '2026-11-08',
      days_overdue: 19,
      last_reminded_at: '2026-11-20T09:00:00Z',
      reminder_count: 1,
      created_at: '2026-09-15T09:00:00Z',
      payments: [{ id: 'pay-3', amount: 20000, payment_method: 'cash', receipt_number: 'REC-2026-0392', paid_at: '2026-10-12T09:30:00Z' }],
    },
    {
      id: 'inv-4',
      student_id: 'stu-4',
      student_name: 'Lina Haddad',
      student_code: 'DEMO-004',
      student_archived: false,
      classes: [{ id: 'cls-3am-a', name: '3AM - Groupe A' }],
      parents_linked: 2,
      label: '1er Trimestre 2026/2027 — Écolage & Cantine',
      amount_due: 45000,
      amount_paid: 45000,
      remaining: 0,
      status: 'paid',
      due_date: '2026-10-15',
      days_overdue: 0,
      last_reminded_at: null,
      reminder_count: 0,
      created_at: '2026-09-15T09:00:00Z',
      payments: [{ id: 'pay-4', amount: 45000, payment_method: 'bank_transfer', receipt_number: 'REC-2026-0401', paid_at: '2026-10-08T11:00:00Z' }],
    },
    {
      id: 'inv-5',
      student_id: 'stu-3',
      student_name: 'Sami Merabet',
      student_code: 'DEMO-003',
      student_archived: false,
      classes: [{ id: 'cls-3am-a', name: '3AM - Groupe A' }],
      parents_linked: 1,
      label: '1er Trimestre 2026/2027 — Écolage',
      amount_due: 38000,
      amount_paid: 0,
      remaining: 38000,
      status: 'unpaid',
      due_date: '2026-11-15',
      days_overdue: 12,
      last_reminded_at: '2026-11-22T09:00:00Z',
      reminder_count: 1,
      created_at: '2026-09-15T09:00:00Z',
      payments: [],
    },
  ];

  const canteenDays = [
    { day: '2026-11-22', weekday: 0, menu: { id: 'mn-0', starter: 'Chorba frik', main: 'Couscous royal aux légumes', dessert: 'Mandarine', allergens: ['gluten'], note: null, published: true } },
    { day: '2026-11-23', weekday: 1, menu: { id: 'mn-1', starter: 'Salade verte & tomates', main: 'Poulet rôti & gratin dauphinois', dessert: 'Yaourt nature', allergens: ['milk'], note: null, published: true } },
    { day: '2026-11-24', weekday: 2, menu: { id: 'mn-2', starter: 'Soupe de légumes', main: 'Filet de colin & riz pilaf', dessert: 'Pomme', allergens: ['fish'], note: null, published: true } },
    { day: '2026-11-25', weekday: 3, menu: { id: 'mn-3', starter: 'Bourek au fromage', main: 'Tajine zitoune au veau', dessert: 'Poire', allergens: ['gluten', 'milk'], note: null, published: true } },
    { day: '2026-11-26', weekday: 4, menu: { id: 'mn-4', starter: 'Harira maison', main: 'Pâtes bolognaise bœuf', dessert: 'Banane', allergens: ['gluten'], note: null, published: true } },
  ];

  const transportRoutes = [
    {
      id: 'rt-1',
      name: 'Ligne 1 — Hydra / El Biar',
      vehicle_plate: '16-24819-125',
      capacity: 30,
      driver_id: 'drv-1',
      driver_name: 'Mourad Khelil',
      assistant_id: null,
      assistant_name: null,
      monthly_price: 6000,
      active: true,
      stops: [
        { id: 'stp-1', route_id: 'rt-1', name: 'Place El Qods — Hydra', position: 1, morning_time: '07:20', evening_time: '16:20' },
        { id: 'stp-2', route_id: 'rt-1', name: 'Val d’Hydra (Arrêt Parc)', position: 2, morning_time: '07:32', evening_time: '16:35' },
        { id: 'stp-3', route_id: 'rt-1', name: 'El Biar — Scala', position: 3, morning_time: '07:45', evening_time: '16:50' },
      ],
    },
    {
      id: 'rt-2',
      name: 'Ligne 2 — Ben Aknoun / Chéraga',
      vehicle_plate: '16-31044-124',
      capacity: 28,
      driver_id: 'drv-2',
      driver_name: 'Sofiane Boudiaf',
      assistant_id: null,
      assistant_name: null,
      monthly_price: 6500,
      active: true,
      stops: [
        { id: 'stp-4', route_id: 'rt-2', name: 'Résidence Chabani', position: 1, morning_time: '07:15', evening_time: '16:25' },
        { id: 'stp-5', route_id: 'rt-2', name: 'Dely Ibrahim — Centre', position: 2, morning_time: '07:30', evening_time: '16:40' },
      ],
    },
  ];

  const conversations = [
    {
      id: 'conv-1',
      school_id: schoolId,
      type: 'direct',
      title: null,
      created_by: 'user-parent-nadia',
      created_at: '2026-11-25T15:00:00Z',
      unread_count: 0,
      participants: [
        { user_id: 'user-parent-nadia', full_name: 'Nadia Benali', role: 'parent' },
        { user_id: 'user-teacher-math', full_name: 'Amina Rahmani', role: 'teacher' },
      ],
      last_message: {
        id: 'msg-2',
        conversation_id: 'conv-1',
        sender_id: 'user-teacher-math',
        sender_name: 'Amina Rahmani',
        content: 'Avec plaisir Mme Benali ! Amina progresse très bien en géométrie cette semaine.',
        created_at: '2026-11-26T09:15:00Z',
      },
    },
    {
      id: 'conv-2',
      school_id: schoolId,
      type: 'direct',
      title: null,
      created_by: 'user-director-1',
      created_at: '2026-11-24T11:00:00Z',
      unread_count: 0,
      participants: [
        { user_id: 'user-director-1', full_name: 'Nora Benali', role: 'principal' },
        { user_id: 'user-parent-nadia', full_name: 'Nadia Benali', role: 'parent' },
      ],
      last_message: {
        id: 'msg-4',
        conversation_id: 'conv-2',
        sender_id: 'user-director-1',
        sender_name: 'Nora Benali',
        content: 'Bonjour Mme Benali, le certificat médical d’Amina a bien été validé.',
        created_at: '2026-11-26T10:30:00Z',
      },
    },
  ];

  const messagesByConv = {
    'conv-1': [
      {
        id: 'msg-1',
        conversation_id: 'conv-1',
        sender_id: 'user-parent-nadia',
        sender_name: 'Nadia Benali',
        content: 'Bonjour Mme Rahmani, Amina a bien reçu la fiche de révision pour la composition de décembre.',
        created_at: '2026-11-26T08:40:00Z',
      },
      {
        id: 'msg-2',
        conversation_id: 'conv-1',
        sender_id: 'user-teacher-math',
        sender_name: 'Amina Rahmani',
        content: 'Avec plaisir Mme Benali ! Amina progresse très bien en géométrie cette semaine.',
        created_at: '2026-11-26T09:15:00Z',
      },
    ],
    'conv-2': [
      {
        id: 'msg-3',
        conversation_id: 'conv-2',
        sender_id: 'user-parent-nadia',
        sender_name: 'Nadia Benali',
        content: 'Bonjour Madame la Directrice, je vous ai transmis le justificatif pour le rendez-vous dentaire d’hier.',
        created_at: '2026-11-26T10:12:00Z',
      },
      {
        id: 'msg-4',
        conversation_id: 'conv-2',
        sender_id: 'user-director-1',
        sender_name: 'Nora Benali',
        content: 'Bonjour Mme Benali, le certificat médical d’Amina a bien été validé.',
        created_at: '2026-11-26T10:30:00Z',
      },
    ],
  };

  const announcements = [
    {
      id: 'ann-1',
      title: 'Calendrier des compositions du 1er Trimestre',
      body: 'Les épreuves trimestrielles se dérouleront du dimanche 6 au jeudi 10 décembre 2026. Les convocations et horaires détaillés sont disponibles dans la rubrique Examens.',
      category: 'exam_period',
      starts_on: '2026-12-06',
      ends_on: '2026-12-10',
      whole_school: true,
      class_ids: [],
      author_id: 'user-director-1',
      author_name: 'Nora Benali',
      created_at: '2026-11-25T09:00:00Z',
      is_read: false,
      read_count: 42,
      recipient_count: 48,
    },
    {
      id: 'ann-2',
      title: 'Réunion parents-professeurs — Remise des bilans',
      body: 'Les créneaux individuels de rencontre avec les enseignants sont ouverts à la réservation directement depuis l’application.',
      category: 'meeting',
      starts_on: '2026-12-14',
      ends_on: '2026-12-14',
      whole_school: false,
      class_ids: ['cls-3am-a'],
      author_id: 'user-director-1',
      author_name: 'Nora Benali',
      created_at: '2026-11-24T11:30:00Z',
      is_read: true,
      read_count: 24,
      recipient_count: 26,
    },
    {
      id: 'ann-3',
      title: 'Sortie scientifique au Jardin d’Essai du Hamma',
      body: 'Les classes de 3AM et 2AM participeront à une sortie pédagogique le mardi 1er décembre de 09h00 à 12h30.',
      category: 'event',
      starts_on: '2026-12-01',
      ends_on: '2026-12-01',
      whole_school: false,
      class_ids: ['cls-3am-a', 'cls-2am-b'],
      author_id: 'user-teacher-sci',
      author_name: 'Samira Khelifi',
      created_at: '2026-11-22T14:00:00Z',
      is_read: true,
      read_count: 35,
      recipient_count: 38,
    },
  ];

  const meetingSlots = [
    {
      id: 'mt-1',
      teacher_id: 'user-teacher-math',
      teacher_name: 'Amina Rahmani',
      class_id: 'cls-3am-a',
      class_name: '3AM - Groupe A',
      starts_at: '2026-12-02T15:30:00Z',
      ends_at: '2026-12-02T15:45:00Z',
      location: 'Salle 104',
      is_booked: true,
      booked_by_me: true,
      parent_name: 'Nadia Benali',
      student_id: 'stu-1',
      student_name: 'Amina Benali',
      note: 'Point sur la préparation au BEM blanc',
    },
    {
      id: 'mt-2',
      teacher_id: 'user-teacher-math',
      teacher_name: 'Amina Rahmani',
      class_id: 'cls-3am-a',
      class_name: '3AM - Groupe A',
      starts_at: '2026-12-02T15:45:00Z',
      ends_at: '2026-12-02T16:00:00Z',
      location: 'Salle 104',
      is_booked: false,
      booked_by_me: false,
      parent_name: null,
      student_id: null,
      student_name: null,
      note: null,
    },
    {
      id: 'mt-3',
      teacher_id: 'user-teacher-fr',
      teacher_name: 'Yacine Mansouri',
      class_id: 'cls-3am-a',
      class_name: '3AM - Groupe A',
      starts_at: '2026-12-03T16:00:00Z',
      ends_at: '2026-12-03T16:15:00Z',
      location: 'Salle 106',
      is_booked: false,
      booked_by_me: false,
      parent_name: null,
      student_id: null,
      student_name: null,
      note: null,
    },
  ];

  let activeRole = 'principal';

  function makeToken(role) {
    const u = users[role];
    const header = Buffer.from(JSON.stringify({ alg: 'RS256', typ: 'JWT' })).toString('base64url');
    const payload = Buffer.from(JSON.stringify({
      sub: u.id,
      user_roles: u.roles,
      demo: true,
      exp: Math.floor(Date.now() / 1000) + 7200,
    })).toString('base64url');
    return `${header}.${payload}.demo-signature`;
  }

  return {
    setRole(role) { activeRole = role; },
    handle(path, method, body) {
      if (path === '/auth/demo') return { enabled: true };
      if (path === '/auth/demo-login' && method === 'POST') {
        activeRole = body?.role && users[body.role] ? body.role : 'principal';
        const tok = makeToken(activeRole);
        return { access_token: tok, refresh_token: `refresh-${activeRole}` };
      }
      if (path === '/auth/logout') return { status: 'ok' };
      if (path === '/users/me') return users[activeRole];
      if (path === '/schools/branding') {
        return { name: schoolName, logo: null, modules: { canteen: true, transport: true } };
      }
      if (path === '/admin/setup-status') return { dismissed: true, completed: 8, total: 8, steps: [] };
      if (path === '/admin/referral') return { code: 'ELAMEL-2026', reward_months: 2, schools: [] };
      if (path === '/admin/semesters') return semesters;
      if (path === '/admin/courses') return courses;
      if (path === '/classes/teachers/all') return teachers;
      if (path === '/admin/students') return students;
      if (path === '/admin/staff') {
        return [
          ...teachers,
          { id: 'user-sec-1', full_name: 'Sofia Haddad', email: 'secretary@demo.educonnect.dz', role: 'secretary' },
          { id: 'drv-1', full_name: 'Mourad Khelil', email: 'driver1@demo.educonnect.dz', role: 'driver' },
        ];
      }
      if (path === '/classes/') return classes;

      if (path === '/admin/analytics/overview') {
        return {
          school_avg: 14.82,
          absence_rate: 3.4,
          adoption_rate: 94,
          class_performance: [
            { class_name: '3AM - Groupe A', average_score: 15.24 },
            { class_name: '2AM - Groupe B', average_score: 14.65 },
            { class_name: '1AS - Sciences', average_score: 14.58 },
          ],
          subject_performance: [
            { subject: 'Mathématiques', average_score: 14.9 },
            { subject: 'Langue Arabe', average_score: 15.1 },
            { subject: 'Français', average_score: 14.4 },
            { subject: 'Physique-Chimie', average_score: 14.2 },
          ],
          top_students: [
            { student_id: 'stu-1', student_name: 'Amina Benali', class_name: '3AM - Groupe A', average_score: 16.62 },
            { student_id: 'stu-4', student_name: 'Lina Haddad', class_name: '3AM - Groupe A', average_score: 15.85 },
            { student_id: 'stu-2', student_name: 'Yacine Khaldi', class_name: '3AM - Groupe A', average_score: 14.90 },
          ],
          struggling_students: [
            { student_id: 'stu-5', student_name: 'Rayan Taleb', class_name: '1AS - Sciences', average_score: 9.45 },
          ],
        };
      }

      if (path === '/admin/analytics/insights') {
        return {
          semester: { id: 'sem-1', name: '1er Trimestre 2026/2027' },
          previous_semester: null,
          semesters: [{ id: 'sem-1', name: '1er Trimestre 2026/2027' }],
          attendance_weeks: [
            { week_start: '2026-10-18', records: 180, absences: 8, lates: 4, absence_rate: 4.4, late_rate: 2.2 },
            { week_start: '2026-10-25', records: 185, absences: 6, lates: 3, absence_rate: 3.2, late_rate: 1.6 },
            { week_start: '2026-11-01', records: 178, absences: 7, lates: 5, absence_rate: 3.9, late_rate: 2.8 },
            { week_start: '2026-11-08', records: 190, absences: 5, lates: 2, absence_rate: 2.6, late_rate: 1.1 },
            { week_start: '2026-11-15', records: 192, absences: 6, lates: 3, absence_rate: 3.1, late_rate: 1.6 },
            { week_start: '2026-11-22', records: 188, absences: 4, lates: 2, absence_rate: 2.1, late_rate: 1.1 },
          ],
          class_attendance: [
            { class_id: 'cls-3am-a', class_name: '3AM - Groupe A', records: 310, absence_rate: 2.4, late_rate: 1.2 },
            { class_id: 'cls-2am-b', class_name: '2AM - Groupe B', records: 280, absence_rate: 3.5, late_rate: 1.8 },
            { class_id: 'cls-1as-s', class_name: '1AS - Sciences', records: 295, absence_rate: 4.1, late_rate: 2.1 },
          ],
          at_risk: [
            {
              student_id: 'stu-5',
              student_name: 'Rayan Taleb',
              class_name: '1AS - Sciences',
              average: 9.45,
              previous_average: 11.2,
              unjustified_absences_30d: 3,
              lates_30d: 2,
              reasons: ['low_average', 'dropping', 'absences'],
            },
          ],
          pending_grade_approvals: 2,
          unjustified_absences_30d: 4,
        };
      }

      if (path === '/admin/attendance/pending') {
        return [
          {
            id: 'pend-1',
            class_id: 'cls-3am-a',
            class_name: '3AM - Groupe A',
            student_id: 'stu-2',
            student_name: 'Yacine Khaldi',
            status: 'absent',
            date: '2026-11-24',
            note: 'Parent notifié automatiquement (08:12)',
            is_justified: false,
            justification_text: 'Rendez-vous dentaire (certificat joint)',
            justification_attachment_url: null,
          },
          {
            id: 'pend-2',
            class_id: 'cls-1as-s',
            class_name: '1AS - Sciences',
            student_id: 'stu-3',
            student_name: 'Sami Merabet',
            status: 'late',
            date: '2026-11-25',
            note: 'Retard de 15 min au 1er cours',
            is_justified: false,
            justification_text: null,
            justification_attachment_url: null,
          },
        ];
      }

      if (path === '/admin/reports/monthly') {
        return {
          month: '2026-11',
          previous_month: '2026-10',
          is_partial: true,
          school_name: schoolName,
          current: {
            attendance_records: 885,
            attendance_rate: 96.6,
            absences: 21,
            unjustified_absences: 4,
            lates: 9,
            parent_notifications: 312,
            active_parents: 142,
            active_teachers: 14,
            grades_entered: 428,
            homework_posted: 64,
            lessons_logged: 118,
            messages: 194,
            announcements: 9,
            report_cards: 78,
            meetings_booked: 28,
            fees_collected: 1450000,
          },
          previous: {
            attendance_records: 840,
            attendance_rate: 95.8,
            absences: 26,
            unjustified_absences: 7,
            lates: 12,
            parent_notifications: 274,
            active_parents: 131,
            active_teachers: 13,
            grades_entered: 310,
            homework_posted: 52,
            lessons_logged: 102,
            messages: 158,
            announcements: 7,
            report_cards: 0,
            meetings_booked: 12,
            fees_collected: 4730000,
          },
          snapshot: { students: 156, students_with_parent: 151, linked_parents: 154, teachers: 14 },
          parent_coverage: 96.8,
          active_parent_rate: 92.2,
          services: {
            canteen_enrolled: 145,
            canteen_menus_published: 5,
            transport_assigned: 62,
            transport_trips: 76,
            transport_delayed_trips: 1,
            transport_unaccounted_alerts: 0,
          },
          class_attendance: [
            { class_id: 'cls-3am-a', class_name: '3AM - Groupe A', attendance_rate: 97.6 },
            { class_id: 'cls-2am-b', class_name: '2AM - Groupe B', attendance_rate: 96.5 },
            { class_id: 'cls-1as-s', class_name: '1AS - Sciences', attendance_rate: 95.9 },
          ],
          available_months: ['2026-11', '2026-10', '2026-09'],
        };
      }

      if (path === '/finance/ledger') {
        return {
          school_name: schoolName,
          auto_reminders: true,
          summary: {
            billed: 6840000,
            collected: 6180000,
            outstanding: 660000,
            overdue: 240000,
            collected_this_month: 1450000,
            collection_rate: 90.4,
            overdue_students: 5,
            overdue_invoices: 6,
          },
          by_class: [
            { class_id: 'cls-3am-a', class_name: '3AM - Groupe A', billed: 2420000, collected: 2290000, outstanding: 130000 },
            { class_id: 'cls-2am-b', class_name: '2AM - Groupe B', billed: 2180000, collected: 1980000, outstanding: 200000 },
          ],
          invoices: ledgerInvoices,
        };
      }

      if (path === '/finance/my-fees') {
        return {
          school_name: schoolName,
          student_name: 'Amina Benali',
          total_remaining: 8000,
          invoices: [inv1, inv2],
        };
      }

      if (path === '/canteen/headcount') {
        return {
          date: '2026-11-26',
          is_school_day: true,
          total: 138,
          absent: 7,
          by_class: [
            { class_id: 'cls-3am-a', class_name: '3AM - Groupe A', expected: 48, absent: 2, attendance_taken: true },
            { class_id: 'cls-2am-b', class_name: '2AM - Groupe B', expected: 46, absent: 3, attendance_taken: true },
            { class_id: 'cls-1as-s', class_name: '1AS - Sciences', expected: 44, absent: 2, attendance_taken: true },
          ],
          by_diet: { none: 131, gluten_free: 4, diabetic: 2, vegetarian: 1 },
          students: [
            { student_id: 'stu-4', student_name: 'Lina Haddad', class_name: '3AM - Groupe A', diet: 'gluten_free', diet_note: 'Sans gluten strict', alert: 'Allergie arachides' },
            { student_id: 'stu-5', student_name: 'Rayan Taleb', class_name: '1AS - Sciences', diet: 'diabetic', diet_note: 'Sans sucre ajouté', alert: null },
            { student_id: 'stu-1', student_name: 'Amina Benali', class_name: '3AM - Groupe A', diet: 'none', diet_note: null, alert: null },
          ],
        };
      }
      if (path === '/canteen/menus') return { week_start: '2026-11-22', days: canteenDays };
      if (path === '/canteen/enrollments') {
        return students.map((s, i) => ({
          student_id: s.id,
          student_name: s.full_name,
          student_code: s.student_id,
          class_name: '3AM - Groupe A',
          enrollment: {
            id: `cen-${i + 1}`,
            student_id: s.id,
            plan: 'monthly',
            weekdays: [0, 1, 2, 3, 4],
            diet: s.id === 'stu-4' ? 'gluten_free' : 'none',
            diet_note: s.id === 'stu-4' ? 'Sans gluten' : null,
            start_date: '2026-09-20',
            end_date: null,
            active: true,
          },
        }));
      }
      if (path === '/canteen/settings') return { monthly_price: 4500, daily_price: 250 };
      if (path === '/canteen/my') {
        return {
          week_start: '2026-11-22',
          prices: { monthly_price: 4500, daily_price: 250 },
          children: [
            {
              student_id: 'stu-1',
              student_name: 'Amina Benali',
              enrollment: { plan: 'monthly', weekdays: [0, 1, 2, 3, 4], diet: 'none', diet_note: null, active: true },
            },
          ],
          days: canteenDays,
        };
      }

      if (path === '/transport/live') {
        return {
          date: '2026-11-26',
          is_school_day: true,
          routes: [
            {
              route_id: 'rt-1',
              route_name: 'Ligne 1 — Hydra / El Biar',
              vehicle_plate: '16-24819-125',
              active: true,
              directions: {
                morning: { trip: { id: 'tr-1', status: 'completed', delay_minutes: 0 }, expected: 24, boarded: 23, dropped: 23, no_show: 1, unaccounted: 0, exceptions: 1 },
                evening: { trip: { id: 'tr-2', status: 'in_progress', delay_minutes: 0 }, expected: 23, boarded: 23, dropped: 14, no_show: 0, unaccounted: 0, exceptions: 0 },
              },
            },
            {
              route_id: 'rt-2',
              route_name: 'Ligne 2 — Ben Aknoun / Chéraga',
              vehicle_plate: '16-31044-124',
              active: true,
              directions: {
                morning: { trip: { id: 'tr-3', status: 'completed', delay_minutes: 0 }, expected: 19, boarded: 19, dropped: 19, no_show: 0, unaccounted: 0, exceptions: 0 },
                evening: { trip: null, expected: 19, boarded: 0, dropped: 0, no_show: 0, unaccounted: 0, exceptions: 0 },
              },
            },
          ],
        };
      }
      if (path === '/transport/routes') return transportRoutes;
      if (path === '/transport/assignments') {
        return students.slice(0, 4).map((s, i) => ({
          student_id: s.id,
          student_name: s.full_name,
          student_code: s.student_id,
          class_name: '3AM - Groupe A',
          assignment: {
            id: `ta-${i + 1}`,
            route_id: 'rt-1',
            route_name: 'Ligne 1 — Hydra / El Biar',
            stop_id: 'stp-2',
            stop_name: 'Val d’Hydra (Arrêt Parc)',
            direction: 'both',
            start_date: '2026-09-20',
            end_date: null,
            active: true,
          },
        }));
      }
      if (path === '/transport/my') {
        return {
          date: '2026-11-26',
          children: [
            {
              student_id: 'stu-1',
              student_name: 'Amina Benali',
              assignment: {
                route_name: 'Ligne 1 — Hydra / El Biar',
                vehicle_plate: '16-24819-125',
                driver_name: 'Mourad Khelil',
                driver_phone: '+213 555 14 22 80',
                stop_name: 'Val d’Hydra (Arrêt Parc)',
                morning_time: '07:32',
                evening_time: '16:35',
                direction: 'both',
                monthly_price: 6000,
              },
              today: {
                morning: { trip_status: 'completed', delay_minutes: 0, student_state: 'dropped', last_event_at: '2026-11-26T07:52:00Z' },
                evening: { trip_status: 'in_progress', delay_minutes: 0, student_state: 'boarded', last_event_at: '2026-11-26T16:10:00Z' },
              },
              exceptions: [],
            },
          ],
        };
      }

      if (path === '/report-cards/preview') return reportCardPreviews;
      if (path === '/report-cards/') {
        if (activeRole === 'parent') {
          return [
            {
              id: 'rc-1',
              semester_name: '1er Trimestre 2026/2027',
              class_name: '3AM - Groupe A',
              overall_average: 16.62,
              rank: 1,
              class_size: 26,
              published_at: '2026-11-24T16:00:00Z',
            },
          ];
        }
        return [
          { id: 'rc-1', student_id: 'stu-1', published_at: '2026-11-24T16:00:00Z' },
          { id: 'rc-2', student_id: 'stu-2', published_at: '2026-11-24T16:00:00Z' },
          { id: 'rc-3', student_id: 'stu-3', published_at: '2026-11-24T16:00:00Z' },
          { id: 'rc-4', student_id: 'stu-4', published_at: '2026-11-24T16:00:00Z' },
        ];
      }
      if (path.startsWith('/report-cards/rc-')) {
        return {
          id: 'rc-1',
          semester_name: '1er Trimestre 2026/2027',
          class_name: '3AM - Groupe A',
          overall_average: 16.62,
          rank: 1,
          class_size: 26,
          published_at: '2026-11-24T16:00:00Z',
          data: reportCardAmina,
        };
      }

      if (path === '/users/students/me') return [students[0], yacineBrother];
      if (path === '/schedule/my') return teacherMySchedule;
      if (path.match(/^\/schedule\/class\/[^/]+\/exams$/)) return examsList;
      if (path.match(/^\/schedule\/class\/[^/]+$/)) return scheduleSlots3am;

      const stuMatch = path.match(/^\/classes\/([^/]+)\/students$/);
      if (stuMatch) return classes.find((c) => c.id === stuMatch[1])?.members ?? students;
      if (path.match(/^\/classes\/[^/]+\/courses$/)) return classCourses;
      if (path.match(/^\/classes\/[^/]+\/health-alerts$/)) {
        return [{ student_id: 'stu-4', student_name: 'Lina Haddad', alert: 'Allergie arachides — Trousse d’urgence à l’infirmerie' }];
      }
      if (path.match(/^\/classes\/[^/]+\/grades\/$/)) return grades3am;
      if (path.match(/^\/classes\/[^/]+\/grades\/student\/[^/]+$/)) return parentGradesAmina;
      if (path.match(/^\/classes\/[^/]+\/attendance\/student\/[^/]+$/)) {
        return [
          { id: 'att-1', class_id: 'cls-3am-a', student_id: 'stu-1', student_name: 'Amina Benali', status: 'present', date: '2026-11-26', note: null, is_justified: false, justification_text: null },
          { id: 'att-2', class_id: 'cls-3am-a', student_id: 'stu-1', student_name: 'Amina Benali', status: 'absent', date: '2026-11-24', note: 'Rendez-vous dentaire', is_justified: true, justification_text: 'Certificat médical validé' },
          { id: 'att-3', class_id: 'cls-3am-a', student_id: 'stu-1', student_name: 'Amina Benali', status: 'present', date: '2026-11-23', note: null, is_justified: false, justification_text: null },
          { id: 'att-4', class_id: 'cls-3am-a', student_id: 'stu-1', student_name: 'Amina Benali', status: 'late', date: '2026-11-18', note: 'Retard 10 min', is_justified: true, justification_text: 'Embouteillage matin' },
        ];
      }
      if (path.match(/^\/classes\/[^/]+\/homework\/$/)) return homeworkList;

      if (path === '/dm/contacts') {
        if (activeRole === 'parent') {
          return [
            { user_id: 'user-teacher-math', full_name: 'Amina Rahmani', role: 'teacher', classes: [{ id: 'cls-3am-a', name: '3AM - Groupe A' }] },
            { user_id: 'user-director-1', full_name: 'Nora Benali', role: 'principal', classes: [] },
          ];
        }
        return [
          { user_id: 'user-parent-nadia', full_name: 'Nadia Benali', role: 'parent', classes: [{ id: 'cls-3am-a', name: '3AM - Groupe A' }] },
          { user_id: 'user-parent-karim', full_name: 'Karim Khaldi', role: 'parent', classes: [{ id: 'cls-3am-a', name: '3AM - Groupe A' }] },
        ];
      }
      if (path === '/dm/conversations') return conversations;
      const msgMatch = path.match(/^\/dm\/conversations\/([^/]+)\/messages$/);
      if (msgMatch) return messagesByConv[msgMatch[1]] ?? [];

      if (path === '/announcements/') return announcements;
      if (path === '/meetings/slots') return meetingSlots;
      if (path === '/documents/') return [];
      if (path === '/documents/settings') return { enabled_types: ['school_certificate', 'enrollment_certificate'], fee_dzd: 0 };
      if (path.match(/^\/documents\/student\/[^/]+\/payments$/)) return [];
      if (path === '/vacations/summary') return { month: '2026-11', total_hours: 18, total_amount_dzd: 27000, pending_count: 0, teachers: [] };
      if (path === '/vacations/sessions') return [];
      if (path === '/vacations/profiles') return [];
      if (path === '/vacations/my-today') return { sessions: [], total_hours: 0, estimated_amount_dzd: 0 };
      if (path.match(/^\/students\/[^/]+\/health$/)) {
        return {
          exists: true,
          student_id: 'stu-1',
          emergency_contacts: [{ name: 'Nadia Benali', relationship: 'Mère', phone: '+213 555 21 34 56' }],
          allergies: 'Aucune allergie connue',
          blood_group: 'O+',
          doctor_name: 'Dr. Benkhelifa',
          doctor_phone: '+213 21 60 12 34',
          consent_given_at: '2026-09-10T10:00:00Z',
        };
      }

      console.warn(`UNHANDLED MOCK PATH: ${method} ${path}`);
      return [];
    },
  };
}

/* ── Main Recording Orchestrator ─────────────────────────────────────────── */

let vite;
let httpServer;
let browser;
let cdpApp;
let profileDir;

const frames = [];
let timeline = [];

async function main() {
  await mkdir(outDir, { recursive: true });

  // 1. Start frame & upload server
  httpServer = http.createServer((req, res) => {
    const reqUrl = new URL(req.url, serverOrigin);
    res.setHeader('Access-Control-Allow-Origin', '*');
    res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
    res.setHeader('Access-Control-Allow-Headers', 'Content-Type');
    if (req.method === 'OPTIONS') {
      res.writeHead(204);
      res.end();
      return;
    }

    if (reqUrl.pathname === '/encoder.html') {
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      res.end(encoderHtml);
      return;
    }

    if (reqUrl.pathname === '/timeline') {
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify(timeline));
      return;
    }

    const frameMatch = reqUrl.pathname.match(/^\/frame\/(\d+)$/);
    if (frameMatch) {
      const idx = Number(frameMatch[1]);
      const buf = frames[idx];
      if (!buf) {
        res.writeHead(404);
        res.end('Frame not found');
        return;
      }
      res.writeHead(200, { 'Content-Type': 'image/jpeg', 'Cache-Control': 'no-store' });
      res.end(buf);
      return;
    }

    if (reqUrl.pathname === '/save' && req.method === 'POST') {
      const name = (reqUrl.searchParams.get('name') || 'demo').replace(/[^a-zA-Z0-9_-]/g, '');
      const ext = (reqUrl.searchParams.get('ext') || 'webm').replace(/[^a-zA-Z0-9]/g, '');
      const filePath = join(outDir, `${name}.${ext}`);
      const chunks = [];
      req.on('data', (chunk) => chunks.push(chunk));
      req.on('end', async () => {
        try {
          const buf = Buffer.concat(chunks);
          await writeFile(filePath, buf);
          res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
          res.end(JSON.stringify({ ok: true, path: filePath, bytes: buf.length }));
        } catch (err) {
          res.writeHead(500);
          res.end(String(err));
        }
      });
      return;
    }

    res.writeHead(404);
    res.end('Not found');
  });

  await new Promise((resolveReady) => httpServer.listen(serverPort, '127.0.0.1', resolveReady));

  // 2. Start Vite
  vite = startVite();
  await waitForFetch(`${webOrigin}/`);

  // 3. Launch Edge headless
  profileDir = await mkdtemp(join(tmpdir(), 'wasel-demo-rec-'));
  browser = spawn(findBrowser(), [
    '--headless=new',
    '--no-sandbox',
    '--disable-gpu',
    '--disable-dev-shm-usage',
    '--no-first-run',
    '--no-default-browser-check',
    '--remote-allow-origins=*',
    `--remote-debugging-port=${debugPort}`,
    `--user-data-dir=${profileDir}`,
    `--window-size=${WIDTH},${HEIGHT}`,
    'about:blank',
  ], { stdio: 'ignore', windowsHide: true });

  const pages = await (await waitForFetch(`http://127.0.0.1:${debugPort}/json/list`)).json();
  const appTarget = pages.find((t) => t.type === 'page');
  if (!appTarget?.webSocketDebuggerUrl) {
    throw new Error('No Edge app page target found');
  }
  cdpApp = connectCdp(appTarget.webSocketDebuggerUrl);
  await cdpApp.ready;

  // Wire App tab CDP & Mock API
  const demoState = createDemoState();
  const browserExceptions = [];
  const consoleErrors = [];
  cdpApp.on('Runtime.exceptionThrown', (ev) => {
    const msg = ev.exceptionDetails?.exception?.description || ev.exceptionDetails?.text || 'Unknown exception';
    browserExceptions.push(msg);
    console.error('[Browser Exception]', msg);
  });
  cdpApp.on('Runtime.consoleAPICalled', (ev) => {
    if (ev.type === 'error') {
      const txt = (ev.args || []).map((a) => a.value ?? a.description ?? '').join(' ');
      consoleErrors.push(txt);
      console.error('[Browser Console Error]', txt);
    }
  });
  cdpApp.on('Fetch.requestPaused', (event) => {
    void (async () => {
      const { requestId, request } = event;
      const headers = [
        { name: 'Access-Control-Allow-Origin', value: webOrigin },
        { name: 'Access-Control-Allow-Credentials', value: 'true' },
        { name: 'Access-Control-Allow-Headers', value: 'authorization,content-type,x-workspace-role' },
        { name: 'Access-Control-Allow-Methods', value: 'GET,POST,PATCH,PUT,DELETE,OPTIONS' },
        { name: 'Access-Control-Expose-Headers', value: 'x-demo-read-only,x-request-id' },
        { name: 'Content-Type', value: 'application/json; charset=utf-8' },
      ];
      if (request.method === 'OPTIONS') {
        await cdpApp.send('Fetch.fulfillRequest', { requestId, responseCode: 204, responseHeaders: headers });
        return;
      }
      let body = {};
      if (request.postData) {
        try { body = JSON.parse(request.postData); } catch {}
      }
      const path = new URL(request.url).pathname;
      const response = demoState.handle(path, request.method, body);
      await cdpApp.send('Fetch.fulfillRequest', {
        requestId,
        responseCode: 200,
        responseHeaders: headers,
        body: Buffer.from(JSON.stringify(response)).toString('base64'),
      });
    })().catch(async (err) => {
      console.error('Mock API error:', err);
      try {
        await cdpApp.send('Fetch.fulfillRequest', {
          requestId: event.requestId,
          responseCode: 500,
          body: Buffer.from(JSON.stringify({ detail: 'Mock API error' })).toString('base64'),
        });
      } catch {}
    });
  });

  await cdpApp.send('Page.enable');
  await cdpApp.send('Runtime.enable');
  await cdpApp.send('Network.enable');
  await cdpApp.send('Emulation.setDeviceMetricsOverride', {
    width: WIDTH,
    height: HEIGHT,
    deviceScaleFactor: 1,
    mobile: false,
  });
  await cdpApp.send('Fetch.enable', {
    patterns: [{ urlPattern: `${apiOrigin}/*`, requestStage: 'Request' }],
  });

  await cdpApp.send('Page.addScriptToEvaluateOnNewDocument', {
    source: `(() => {
      if (location.origin !== ${JSON.stringify(webOrigin)}) return;
      localStorage.setItem('educonnect_locale', 'fr');

      function ensureCursor() {
        if (document.getElementById('demo-rec-cursor')) return;
        const style = document.createElement('style');
        style.textContent = \`
          #demo-rec-cursor {
            position: fixed;
            left: -40px;
            top: -40px;
            width: 22px;
            height: 22px;
            pointer-events: none;
            z-index: 999999;
            transform: translate(-3px, -2px);
            filter: drop-shadow(0 2px 6px rgba(0,0,0,0.32));
          }
          .demo-rec-ripple {
            position: fixed;
            width: 34px;
            height: 34px;
            margin-left: -17px;
            margin-top: -17px;
            border-radius: 999px;
            border: 2.5px solid #0d655d;
            background: rgba(13, 101, 93, 0.16);
            pointer-events: none;
            z-index: 999998;
            animation: demoRipple 0.42s ease-out forwards;
          }
          @keyframes demoRipple {
            0% { transform: scale(0.35); opacity: 0.95; }
            100% { transform: scale(1.45); opacity: 0; }
          }
        \`;
        document.head.appendChild(style);
        const cur = document.createElement('div');
        cur.id = 'demo-rec-cursor';
        cur.innerHTML = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none"><path d="M4 2L20 11.5L12.5 13.5L9.5 21L4 2Z" fill="#0D9488" stroke="#FFFFFF" stroke-width="2" stroke-linejoin="round"/></svg>';
        document.body.appendChild(cur);
        window.__cursorPos = window.__cursorPos || { x: 640, y: 360 };
        cur.style.left = window.__cursorPos.x + 'px';
        cur.style.top = window.__cursorPos.y + 'px';
      }

      window.__demoMoveCursor = (x, y) => {
        ensureCursor();
        window.__cursorPos = { x, y };
        const cur = document.getElementById('demo-rec-cursor');
        cur.style.left = x + 'px';
        cur.style.top = y + 'px';
      };

      window.__demoClickEffect = (x, y) => {
        ensureCursor();
        const r = document.createElement('div');
        r.className = 'demo-rec-ripple';
        r.style.left = x + 'px';
        r.style.top = y + 'px';
        document.body.appendChild(r);
        setTimeout(() => r.remove(), 480);
      };

      if (document.body) ensureCursor();
      else document.addEventListener('DOMContentLoaded', ensureCursor, { once: true });
    })();`,
  });

  async function evalApp(expr) {
    const res = await cdpApp.send('Runtime.evaluate', {
      expression: expr,
      awaitPromise: true,
      returnByValue: true,
      userGesture: true,
    });
    if (res.exceptionDetails) {
      throw new Error(res.exceptionDetails.exception?.description || res.exceptionDetails.text || 'App eval failed');
    }
    return res.result.value;
  }

  async function waitForApp(expr, description, timeout = 25000) {
    const start = Date.now();
    while (Date.now() - start < timeout) {
      if (await evalApp(`Boolean(${expr})`)) return;
      await delay(100);
    }
    const diag = await evalApp('JSON.stringify({ href: location.href, ready: document.readyState, html: document.body?.innerHTML?.slice(0, 600), text: document.body?.innerText?.slice(0, 600) })');
    throw new Error(`Timed out waiting for ${description}. Diag: ${diag} | Vite: ${vite.output().slice(-600)} | Exceptions: ${JSON.stringify(browserExceptions)} | Console: ${JSON.stringify(consoleErrors)}`);
  }

  async function captureFrame(holdMs) {
    const { data } = await cdpApp.send('Page.captureScreenshot', { format: 'jpeg', quality: 90 }, 20000);
    const id = frames.length;
    frames.push(Buffer.from(data, 'base64'));
    timeline.push({ id, holdMs });
  }

  async function hold(ms) {
    await captureFrame(ms);
  }

  let cursorX = 640;
  let cursorY = 360;

  async function glideTo(targetX, targetY, durationMs = 360) {
    const steps = Math.max(4, Math.round(durationMs / FRAME_MS));
    const startX = cursorX;
    const startY = cursorY;
    for (let i = 1; i <= steps; i += 1) {
      const t = i / steps;
      const ease = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
      const x = Math.round(startX + (targetX - startX) * ease);
      const y = Math.round(startY + (targetY - startY) * ease);
      await evalApp(`window.__demoMoveCursor(${x}, ${y})`);
      await captureFrame(FRAME_MS);
    }
    cursorX = targetX;
    cursorY = targetY;
  }

  async function findByText(selector, text, exact = true) {
    const expr = `(() => {
      const expected = ${JSON.stringify(text)};
      const el = [...document.querySelectorAll(${JSON.stringify(selector)})].find((node) => {
        const content = node.textContent.replace(/\\s+/g, ' ').trim();
        return node.getClientRects().length > 0 && (${exact ? 'content === expected' : 'content.includes(expected)'});
      });
      if (!el) return null;
      const rect = el.getBoundingClientRect();
      return {
        x: Math.round(rect.left + rect.width / 2),
        y: Math.round(rect.top + rect.height / 2),
        inView: rect.top >= 40 && rect.bottom <= ${HEIGHT - 20}
      };
    })()`;
    await waitForApp(expr, `${text} in ${selector}`);
    return await evalApp(expr);
  }

  async function clickText(selector, text, exact = true) {
    let info = await findByText(selector, text, exact);
    if (!info.inView) {
      await evalApp(`(() => {
        const expected = ${JSON.stringify(text)};
        const el = [...document.querySelectorAll(${JSON.stringify(selector)})].find((node) => {
          const content = node.textContent.replace(/\\s+/g, ' ').trim();
          return node.getClientRects().length > 0 && (${exact ? 'content === expected' : 'content.includes(expected)'});
        });
        el?.scrollIntoView({ block: 'center' });
      })()`);
      await delay(120);
      info = await findByText(selector, text, exact);
    }
    await glideTo(info.x, info.y, 320);
    await evalApp(`(() => {
      window.__demoClickEffect(${info.x}, ${info.y});
      const expected = ${JSON.stringify(text)};
      const el = [...document.querySelectorAll(${JSON.stringify(selector)})].find((node) => {
        const content = node.textContent.replace(/\\s+/g, ' ').trim();
        return node.getClientRects().length > 0 && (${exact ? 'content === expected' : 'content.includes(expected)'});
      });
      el?.click();
    })()`);
    await captureFrame(180);
  }

  async function clickSelector(selector) {
    const expr = `(() => {
      const el = document.querySelector(${JSON.stringify(selector)});
      if (!el || el.getClientRects().length === 0) return null;
      const rect = el.getBoundingClientRect();
      return { x: Math.round(rect.left + rect.width / 2), y: Math.round(rect.top + rect.height / 2) };
    })()`;
    await waitForApp(expr, selector);
    const info = await evalApp(expr);
    await glideTo(info.x, info.y, 300);
    await evalApp(`(() => {
      window.__demoClickEffect(${info.x}, ${info.y});
      document.querySelector(${JSON.stringify(selector)})?.click();
    })()`);
    await captureFrame(180);
  }

  async function smoothScrollTo(targetY, durationMs = 560) {
    const currentY = await evalApp('window.scrollY');
    const maxScroll = await evalApp('Math.max(0, document.documentElement.scrollHeight - window.innerHeight)');
    const dest = Math.max(0, Math.min(targetY, maxScroll));
    if (Math.abs(dest - currentY) < 10) return;
    const steps = Math.max(6, Math.round(durationMs / FRAME_MS));
    for (let i = 1; i <= steps; i += 1) {
      const t = i / steps;
      const ease = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
      const y = Math.round(currentY + (dest - currentY) * ease);
      await evalApp(`window.scrollTo(0, ${y})`);
      await captureFrame(FRAME_MS);
    }
  }

  async function resetSession() {
    frames.length = 0;
    timeline = [];
    cursorX = 640;
    cursorY = 360;
    console.log('  -> Navigating to /login...');
    await cdpApp.send('Page.navigate', { url: 'about:blank' });
    await delay(150);
    await cdpApp.send('Page.navigate', { url: `${webOrigin}/login` });
    await waitForApp(`document.querySelector('.login-demo-roles button')`, 'login demo buttons', 35000);
    await evalApp(`(() => {
      localStorage.clear();
      sessionStorage.clear();
      localStorage.setItem('educonnect_locale', 'fr');
    })()`);
    await cdpApp.send('Page.reload', { ignoreCache: true });
    await waitForApp(`document.querySelector('.login-demo-roles button')`, 'french login page', 25000);
    await delay(450);
    console.log('  -> Login page ready.');
  }

  async function encodeVideo(outName) {
    console.log(`  -> Encoding ${outName} (${frames.length} unique frames, ${timeline.length} timeline steps)...`);
    await cdpApp.send('Page.navigate', { url: `${serverOrigin}/encoder.html` });
    await waitForApp(`typeof window.encodeTimeline === 'function'`, 'encoder page', 15000);
    const res = await cdpApp.send('Runtime.evaluate', {
      expression: `window.encodeTimeline(${JSON.stringify(outName)})`,
      awaitPromise: true,
      returnByValue: true,
    }, 180000);
    if (res.exceptionDetails) {
      throw new Error(res.exceptionDetails.exception?.description || 'Encoder failed');
    }
    const info = res.result.value;
    const stats = await stat(info.path);
    console.log(`Saved ${info.path} (${(stats.size / 1024).toFixed(1)} KB, ${info.durationSec}s, ${info.mimeType}, ${info.uniqueFrames} unique frames)`);
    return info;
  }

  /* ── 1. DIRECTEUR ─────────────────────────────────────────────────────── */
  console.log('Recording 1/3: Directeur...');
  await resetSession();
  await hold(1300);
  await clickText('.login-demo-role', 'Directeur');
  await waitForApp(`document.querySelector('.director-page') && document.querySelector('.recharts-wrapper svg')`, 'director overview');
  await delay(600);
  await hold(1800);

  await smoothScrollTo(460, 560);
  await hold(1500);
  await smoothScrollTo(980, 560);
  await hold(1500);
  await smoothScrollTo(0, 480);

  await clickText('.sidebar-link', 'Bilan mensuel');
  await waitForApp(`document.querySelector('.monthly-report')`, 'monthly report');
  await delay(450);
  await hold(1700);
  await smoothScrollTo(380, 520);
  await hold(1500);
  await smoothScrollTo(0, 420);

  await clickText('.sidebar-link', 'Emploi du temps');
  await waitForApp(`document.querySelector('.timetable-shell')`, 'director timetable');
  await delay(500);
  await hold(2000);
  await smoothScrollTo(260, 480);
  await hold(1400);
  await smoothScrollTo(0, 400);

  await clickText('.sidebar-link', 'Frais scolaires');
  await waitForApp(`document.querySelector('.fees-summary')`, 'fees panel');
  await delay(450);
  await hold(1700);
  await smoothScrollTo(320, 480);
  await hold(1500);
  await smoothScrollTo(0, 400);

  await clickText('.sidebar-link', 'Cantine');
  await waitForApp(`document.body.innerText.includes('Effectif du jour')`, 'canteen panel');
  await delay(450);
  await hold(1500);
  await clickText('.tab-bar .tab-button', 'Menus');
  await waitForApp(`document.body.innerText.includes('Couscous royal')`, 'canteen menus');
  await delay(300);
  await hold(1500);

  await clickText('.sidebar-link', 'Transport');
  await waitForApp(`document.body.innerText.includes('Ligne 1 — Hydra')`, 'transport live');
  await delay(450);
  await hold(1500);
  await clickText('.tab-bar .tab-button', 'Lignes & arrêts');
  await waitForApp(`document.body.innerText.includes('Place El Qods')`, 'transport routes');
  await delay(300);
  await hold(1400);

  await clickText('.sidebar-link', 'Bulletins');
  await waitForApp(`document.querySelector('.clickable-row')`, 'report cards admin');
  await delay(400);
  await hold(1100);
  await clickSelector('.clickable-row');
  await waitForApp(`document.querySelector('.report-card-sheet')`, 'report card preview');
  await delay(400);
  await smoothScrollTo(360, 520);
  await hold(1900);
  await smoothScrollTo(0, 420);

  await clickText('.sidebar-link', 'Messagerie');
  await waitForApp(`document.querySelector('.chat-sim-container')`, 'director messages');
  await delay(450);
  await hold(1600);

  await encodeVideo('demo_01_directeur_16x9');

  /* ── 2. ENSEIGNANT ────────────────────────────────────────────────────── */
  console.log('Recording 2/3: Enseignant...');
  await resetSession();
  await hold(1300);
  await clickText('.login-demo-role', 'Enseignant');
  await waitForApp(`document.querySelector('.teacher-page') && document.querySelector('.teacher-attendance-table tbody tr')`, 'teacher dashboard');
  await delay(550);
  await hold(1800);

  await smoothScrollTo(320, 520);
  await hold(900);
  await clickText('.teacher-attendance-actions .btn-secondary', 'Tous présents');
  await hold(900);
  await clickText('.teacher-attendance-table tbody tr:nth-child(2) .attendance-btn', 'Absent');
  await hold(1600);
  await smoothScrollTo(0, 420);

  await clickText('.teacher-page .dashboard-tabs [role="tab"]', 'Notes');
  await waitForApp(`document.querySelector('.teacher-grade-form')`, 'teacher grades');
  await delay(450);
  await hold(1700);
  await smoothScrollTo(300, 480);
  await hold(1400);
  await smoothScrollTo(0, 400);

  await clickText('.teacher-page .dashboard-tabs [role="tab"]', 'Devoirs et examens');
  await waitForApp(`document.querySelector('.teacher-homework-form')`, 'teacher homework');
  await delay(450);
  await hold(1600);
  await smoothScrollTo(320, 480);
  await hold(1400);
  await smoothScrollTo(0, 400);

  await clickText('.teacher-page .dashboard-tabs [role="tab"]', 'Emploi du temps');
  await waitForApp(`document.querySelector('.timetable-shell')`, 'teacher timetable');
  await delay(500);
  await hold(2000);
  await smoothScrollTo(420, 540);
  await hold(1500);
  await smoothScrollTo(0, 420);

  await clickText('.compact-header-dropdowns .header-dropdown-trigger', 'Communication');
  await clickText('.header-dropdown-menu [role="menuitem"]', 'Messagerie parents');
  await waitForApp(`document.querySelector('.chat-sim-container')`, 'teacher chat');
  await delay(450);
  await hold(1700);

  await clickText('.compact-header-dropdowns .header-dropdown-trigger', 'Communication');
  await clickText('.header-dropdown-menu [role="menuitem"]', 'Rendez-vous');
  await waitForApp(`document.body.innerText.includes('Nadia Benali')`, 'teacher meetings');
  await delay(400);
  await hold(1500);

  await clickText('.compact-header-dropdowns .header-dropdown-trigger', 'Communication');
  await clickText('.header-dropdown-menu [role="menuitem"]', 'Annonces');
  await waitForApp(`document.body.innerText.includes('Calendrier des compositions')`, 'teacher announcements');
  await delay(400);
  await hold(1500);

  await encodeVideo('demo_02_enseignant_16x9');

  /* ── 3. PARENT ────────────────────────────────────────────────────────── */
  console.log('Recording 3/3: Parent...');
  await resetSession();
  await hold(1300);
  await clickText('.login-demo-role', 'Parent');
  await waitForApp(`document.querySelector('.parent-page') && document.querySelector('.parent-overview')`, 'parent dashboard');
  await delay(550);
  await hold(1900);
  await smoothScrollTo(280, 480);
  await hold(1400);
  await smoothScrollTo(0, 400);

  await clickText('.parent-primary-nav [role="tab"]', 'Travail scolaire');
  await waitForApp(`document.querySelector('.recharts-wrapper svg')`, 'parent grades chart');
  await delay(650);
  await hold(1900);
  await smoothScrollTo(260, 480);
  await hold(1300);
  await smoothScrollTo(0, 380);

  await clickText('.parent-secondary-tabs [role="tab"]', 'Devoirs et examens');
  await waitForApp(`document.querySelector('.homework-parent-list')`, 'parent homework');
  await delay(350);
  await hold(1500);

  await clickText('.parent-secondary-tabs [role="tab"]', 'Examens programmés');
  await waitForApp(`document.querySelector('.exam-schedule-card')`, 'parent exams');
  await delay(350);
  await hold(1500);

  await clickText('.parent-primary-nav [role="tab"]', 'Présence et vie scolaire');
  await waitForApp(`document.body.innerText.includes('Certificat médical validé')`, 'parent attendance');
  await delay(400);
  await hold(1500);

  await clickText('.parent-secondary-tabs [role="tab"]', 'Planning');
  await waitForApp(`document.querySelector('.timetable-shell')`, 'parent timetable');
  await delay(500);
  await hold(2000);

  await clickText('.parent-primary-nav [role="tab"]', 'Documents et frais');
  await waitForApp(`document.body.innerText.includes('1er Trimestre 2026/2027')`, 'parent report cards');
  await delay(400);
  await clickText('.announcement-item-header', '1er Trimestre 2026/2027', false);
  await waitForApp(`document.querySelector('.report-card-sheet')`, 'parent report card sheet');
  await delay(450);
  await smoothScrollTo(380, 520);
  await hold(2000);
  await smoothScrollTo(0, 400);

  await clickText('.parent-secondary-tabs [role="tab"]', 'Frais');
  await waitForApp(`document.querySelector('.parent-fee-card')`, 'parent fees');
  await delay(400);
  await hold(1500);
  await clickText('.fees-payments .btn-secondary', 'Reçu');
  await waitForApp(`document.querySelector('.fee-receipt-sheet')`, 'fee receipt modal');
  await delay(350);
  await hold(1700);
  await clickSelector('.record-modal button[aria-label="Fermer"]');
  await delay(250);

  await clickText('.parent-primary-nav [role="tab"]', 'Services');
  await waitForApp(`document.body.innerText.includes('Couscous royal')`, 'parent canteen');
  await delay(400);
  await hold(1600);

  await clickText('.parent-secondary-tabs [role="tab"]', 'Transport');
  await waitForApp(`document.body.innerText.includes('Ligne 1 — Hydra')`, 'parent transport');
  await delay(400);
  await hold(1600);

  await clickText('.parent-primary-nav [role="tab"]', 'Communication');
  await waitForApp(`document.querySelector('.chat-sim-container')`, 'parent messages');
  await delay(450);
  await hold(1600);

  await clickText('.parent-secondary-tabs [role="tab"]', 'Annonces');
  await waitForApp(`document.body.innerText.includes('Calendrier des compositions')`, 'parent announcements');
  await delay(400);
  await hold(1500);

  await encodeVideo('demo_03_parent_16x9');

  if (browserExceptions.length > 0) {
    console.warn('Browser exceptions:', browserExceptions);
  }
  console.log('All 3 demo screen recordings completed successfully!');
}

try {
  await main();
} finally {
  cdpApp?.close();
  if (browser && !browser.killed) browser.kill();
  if (vite && !vite.child.killed) vite.child.kill();
  if (httpServer) httpServer.close();
  if (profileDir) {
    await delay(300);
    await rm(profileDir, { recursive: true, force: true }).catch(() => {});
  }
}
