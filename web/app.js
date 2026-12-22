const input = document.querySelector('#audio-file');
const selection = document.querySelector('#selection');
const filename = document.querySelector('#filename');
const start = document.querySelector('#start');
const statusBox = document.querySelector('#status');
const errorBox = document.querySelector('#error');
const result = document.querySelector('#result');
const transcript = document.querySelector('#transcript');
const faStatus = { queued: 'فایل در صف پردازش قرار گرفت…', processing: 'در حال پیاده‌سازی صوت؛ ممکن است کمی زمان ببرد…' };
let selectedFile;
let activeJob;

input.addEventListener('change', () => {
  selectedFile = input.files?.[0];
  errorBox.hidden = true;
  result.hidden = true;
  if (!selectedFile) { selection.hidden = true; return; }
  filename.textContent = `${selectedFile.name} · ${formatSize(selectedFile.size)}`;
  selection.hidden = false;
});

start.addEventListener('click', async () => {
  if (!selectedFile) return;
  start.disabled = true;
  errorBox.hidden = true;
  result.hidden = true;
  showStatus('فایل در حال بارگذاری است…');
  try {
    const data = new FormData();
    data.append('file', selectedFile);
    const response = await fetch('/api/jobs', { method: 'POST', body: data });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || 'بارگذاری فایل انجام نشد.');
    activeJob = payload.id;
    await pollJob();
  } catch (error) {
    showError(error.message || 'ارتباط با سرور برقرار نشد.');
  } finally {
    start.disabled = false;
  }
});

async function pollJob() {
  while (activeJob) {
    const response = await fetch(`/api/jobs/${activeJob}`);
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || 'وضعیت درخواست دریافت نشد.');
    if (payload.status === 'complete') {
      statusBox.hidden = true;
      transcript.value = payload.text;
      result.hidden = false;
      result.scrollIntoView({ behavior: 'smooth', block: 'start' });
      return;
    }
    if (payload.status === 'failed') throw new Error(payload.error || 'پیاده‌سازی انجام نشد.');
    showStatus(faStatus[payload.status] || 'در حال آماده‌سازی…');
    await new Promise(resolve => setTimeout(resolve, 1800));
  }
}

document.querySelector('#copy').addEventListener('click', async event => {
  try {
    await navigator.clipboard.writeText(transcript.value);
    event.currentTarget.textContent = 'کپی شد';
    setTimeout(() => { event.currentTarget.textContent = 'کپی متن'; }, 1600);
  } catch {
    transcript.select();
    document.execCommand('copy');
  }
});

document.querySelector('#download').addEventListener('click', async () => {
  const response = await fetch(`/api/jobs/${activeJob}/download`);
  if (!response.ok) { showError('دریافت فایل ممکن نشد.'); return; }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = (selectedFile?.name || 'transcript').replace(/\.[^.]+$/, '') + '.txt';
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
});

function showStatus(message) {
  statusBox.innerHTML = '<span class="spinner" aria-hidden="true"></span><span></span>';
  statusBox.lastElementChild.textContent = message;
  statusBox.hidden = false;
}
function showError(message) {
  statusBox.hidden = true;
  errorBox.textContent = message;
  errorBox.hidden = false;
}
function formatSize(bytes) {
  if (bytes < 1024 * 1024) return `${Math.ceil(bytes / 1024)} کیلوبایت`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} مگابایت`;
}
