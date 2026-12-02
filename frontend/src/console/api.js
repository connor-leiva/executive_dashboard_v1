import { DEFAULT_TENANT_HOST, TENANT_HOST_KEY } from "./constants.js";
// The SAME session the dashboard and the portal use -- one key, one host, one rule.
// The console used to keep its own copy, which read and cleared only localStorage;
// see session.js for the three ways that diverged.
import { clearToken, readToken, writeToken } from "../session.js";

const FALLBACK_API_BASE = "http://localhost:8000/api/v1";

function trimSlash(value) {
  return String(value || "").replace(/\/+$/, "");
}

function apiV1Base() {
  return trimSlash(import.meta.env.VITE_API_BASE || FALLBACK_API_BASE);
}

function apiRoot() {
  return apiV1Base().replace(/\/api\/v1$/, "");
}

function query(path, params) {
  const entries = Object.entries(params || {}).filter(([, value]) => value !== undefined && value !== null && value !== "");
  if (!entries.length) return path;
  return `${path}?${new URLSearchParams(entries).toString()}`;
}

function defaultTenantHost() {
  if (typeof window === "undefined") return DEFAULT_TENANT_HOST;
  const host = window.location.hostname || "";
  // <slug>.localhost names its workspace the same way the deployed subdomain does; bare
  // localhost names none, and the sign-in asks.
  if (host.endsWith(".localhost")) return host;
  if (host === "localhost" || host === "127.0.0.1") return DEFAULT_TENANT_HOST;
  return host || DEFAULT_TENANT_HOST;
}

export function getTenantHost() {
  if (typeof window === "undefined") return DEFAULT_TENANT_HOST;
  return localStorage.getItem(TENANT_HOST_KEY) || defaultTenantHost();
}

export function setTenantHost(host) {
  if (typeof window === "undefined") return;
  const value = String(host || "").trim().toLowerCase();
  if (value) localStorage.setItem(TENANT_HOST_KEY, value);
  else localStorage.removeItem(TENANT_HOST_KEY);
}

export function hasToken() {
  return Boolean(typeof window !== "undefined" && readToken());
}

export function logout() {
  if (typeof window === "undefined") return;
  clearToken();
}

export function tenantHeaders(extra) {
  const headers = { ...(extra || {}) };
  headers["X-Tenant-Host"] = getTenantHost();
  return headers;
}

export function authHeaders(extra) {
  const headers = tenantHeaders(extra);
  const token = typeof window !== "undefined" ? readToken() : null;
  if (token) headers.Authorization = `Bearer ${token}`;
  return headers;
}

/* THE SERVER'S 422 DETAIL IS NOT A STRING. `_unprocessable` answers
   {"detail": {"errors": [{"field": ..., "message": ...}]}}, while every page in this console
   does `setError(err.detail || err.message)` and renders the result. So an object went straight
   into JSX, React threw #31 ("objects are not valid as a React child") and the ENTIRE console
   went blank — on a validation error, which is the most ordinary thing a form can produce.
   Eight call sites carried the same line, so flattening it at the source fixes all of them and
   means a page added later cannot reintroduce it. */
/* NAME THE FIELD. This dropped it and rendered the message alone, so a 422 surfaced as the bare
   word "Required." with nothing saying required WHAT -- which is what a failed New course looked
   like: one word, beside an unrelated button, apparently refusing to explain itself. The server
   always sends the field; there was no reason not to use it. */
function detailText(detail) {
  if (typeof detail === "string") return detail;
  const errors = detail && detail.errors;
  if (Array.isArray(errors) && errors.length) {
    return errors
      .map((e) => {
        if (!e || !e.message) return "";
        // snake_case is the wire format, not something to show somebody: required_for_onboarding
        // reads as "Required for onboarding".
        const field = String(e.field || "").replace(/_/g, " ").trim();
        if (!field) return e.message;
        return `${field.charAt(0).toUpperCase()}${field.slice(1)}: ${e.message}`;
      })
      .filter(Boolean)
      .join(" ");
  }
  return "";
}

/* A page whose boxes are labelled differently from the wire's keys names the field its own way:
   `name(key)` gives the page's label for a key ("owns_items.1.url" -> "Owned item 2, link"), or
   null, in which case the plain text above is used. */
export function namedError(err, name) {
  const errors = Array.isArray(err?.errors) ? err.errors : [];
  const named = errors.map((e) => (e && e.message && name(e.field) ? `${name(e.field)}: ${e.message}` : null));
  return errors.length && named.every(Boolean) ? named.join(" ") : err?.detail || err?.message || "";
}

async function throwFor(res) {
  const raw = await res.text();
  let parsed = raw;
  try {
    parsed = JSON.parse(raw).detail ?? raw;
  } catch {
    parsed = raw;
  }
  const text = detailText(parsed) || `${res.status} ${res.statusText}`;
  const err = new Error(text);
  err.status = res.status;
  err.detail = text;                                // always renderable
  // Kept structured for anything that wants to mark the offending field rather than print it.
  err.errors = (parsed && parsed.errors) || null;
  throw err;
}

async function request(base, path, options = {}) {
  const res = await fetch(`${base}${path}`, options);
  if (!res.ok) await throwFor(res);
  if (res.status === 204) return null;
  return res.json();
}

function consoleGet(path) {
  return request(apiRoot(), `/api/console${path}`, { headers: authHeaders() });
}

function consolePath(path) {
  return `${apiRoot()}/api/console${path}`;
}

function consoleSend(method, path, body) {
  return request(apiRoot(), `/api/console${path}`, {
    method,
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

function consoleUpload(path, fields) {
  const form = new FormData();
  Object.entries(fields || {}).forEach(([key, value]) => {
    if (value !== undefined && value !== null) form.append(key, value);
  });
  return request(apiRoot(), `/api/console${path}`, {
    method: "POST",
    headers: authHeaders(),
    body: form,
  });
}

export async function login(email, password, tenantHost, remember = false) {
  setTenantHost(tenantHost);
  const data = await request(apiV1Base(), "/auth/login", {
    method: "POST",
    headers: tenantHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ email, password, remember }),
  });
  // `remember` decides the SERVER's expiry and WHERE this is kept, together. Sending one without
  // the other is how the console ended up storing a short-lived token past the tab closing.
  writeToken(data.token, remember);
  return data;
}

/* The signed-out calls: no session, but still this workspace. The tenant host comes from the
   console's own stored value rather than window.location, because the console can be pointed at
   another workspace (and is, in local development). */
export async function postPublic(path, body) {
  return request(apiV1Base(), path, {
    method: "POST",
    headers: tenantHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(body || {}),
  });
}

/** A public API URL, for an <img> that sends no headers (a workspace's logo). */
export function publicUrl(path) {
  return path ? `${apiV1Base()}${path}` : "";
}

export async function getPublic(path) {
  return request(apiV1Base(), path, { headers: tenantHeaders() });
}

export const getConfig = () => consoleGet("/config");
export const getOverview = () => consoleGet("/overview");
export const getWorkspace = () => consoleGet("/workspace");
export const getAiSkill = () => consoleGet("/ai-skill");
export const uploadAiSkill = (fields) => consoleUpload("/ai-skill", fields);
export const patchWorkspace = (body) => consoleSend("PATCH", "/workspace", body);
export const uploadWorkspaceLogo = (kind, file) => consoleUpload("/workspace/logo", { kind, file });
export const uploadCourseCover = (courseId, file) => consoleUpload(`/courses/${courseId}/cover`, { file });
export const deleteCourseCover = (courseId) => consoleSend("DELETE", `/courses/${courseId}/cover`);
export async function getCourseCover(courseId) {
  const res = await fetch(consolePath(`/courses/${courseId}/cover`), { headers: authHeaders() });
  if (!res.ok) await throwFor(res);
  return res.blob();
}
export const getMarketing = () => consoleGet("/marketing");
export const getMarketingRequests = (params) => consoleGet(query("/marketing/requests", params));
export const patchMarketingRequest = (id, body) => consoleSend("PATCH", `/marketing/requests/${id}`, body);
export const patchMarketing = (body) => consoleSend("PATCH", "/marketing", body);
export const testMarketing = () => consoleSend("POST", "/marketing/test", {});
export const getSlack = () => consoleGet("/slack");
export const patchSlack = (body) => consoleSend("PATCH", "/slack", body);
export const getRoles = () => consoleGet("/roles");
export const patchRole = (roleId, body) => consoleSend("PATCH", `/roles/${roleId}`, body);
export const getPermissions = () => consoleGet("/permissions");
export const putPermissions = (body) => consoleSend("PUT", "/permissions", body);
export const getMembers = (params) => consoleGet(query("/members", params));
export const inviteMember = (body) => consoleSend("POST", "/members/invite", body);
export const patchMember = (memberId, body) => consoleSend("PATCH", `/members/${memberId}`, body);
export const sendMemberInvite = (memberId) => consoleSend("POST", `/members/${memberId}/send-invite`, {});
export const deleteMember = (memberId) => consoleSend("DELETE", `/members/${memberId}`);
export const syncMembers = () => consoleSend("POST", "/members/sync");
export const getCourses = () => consoleGet("/courses");
export const getCourse = (courseId) => consoleGet(`/courses/${courseId}`);
export const createCourse = (body) => consoleSend("POST", "/courses", body);
export const patchCourse = (courseId, body) => consoleSend("PATCH", `/courses/${courseId}`, body);
export const deleteCourse = (courseId) => consoleSend("DELETE", `/courses/${courseId}`);
export const putCourseRoles = (courseId, body) => consoleSend("PUT", `/courses/${courseId}/roles`, body);
export const putLessonOrder = (courseId, body) => consoleSend("PUT", `/courses/${courseId}/lessons/order`, body);
export const createLesson = (courseId, body) => consoleSend("POST", `/courses/${courseId}/lessons`, body);
export const patchLesson = (courseId, lessonId, body) => consoleSend("PATCH", `/courses/${courseId}/lessons/${lessonId}`, body);
export const addLessonAttachment = (courseId, lessonId, fields) =>
  consoleUpload(`/courses/${courseId}/lessons/${lessonId}/attachments`, fields);
export const deleteLessonAttachment = (courseId, lessonId, attachmentId) =>
  consoleSend("DELETE", `/courses/${courseId}/lessons/${lessonId}/attachments/${attachmentId}`);
export const deleteLesson = (courseId, lessonId) => consoleSend("DELETE", `/courses/${courseId}/lessons/${lessonId}`);
export const deleteLessonVideo = (courseId, lessonId) =>
  consoleSend("DELETE", `/courses/${courseId}/lessons/${lessonId}/video`);

/* Direct-to-bucket when the API says so, through the API when it doesn't (local dev, no bucket).
   Multipart uploads remember completed part ETags in sessionStorage so a refresh of this tab
   can ask for the remaining part URLs instead of starting over. A 409 means that upload id
   expired; start clean. */
function putBytes(url, body, headers, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", url);
    Object.entries(headers || {}).forEach(([key, value]) => {
      if (value) xhr.setRequestHeader(key, value);
    });
    xhr.upload.onprogress = (event) => {
      if (onProgress && event.lengthComputable) onProgress(event.loaded, event.total);
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(xhr.getResponseHeader("ETag") || "");
        return;
      }
      reject(new Error(`Upload failed (${xhr.status}).`));
    };
    xhr.onerror = () => reject(new Error(
      "Upload failed. A direct-to-bucket upload needs the bucket to allow PUT from this site and to expose the ETag header."));
    xhr.send(body);
  });
}

function proxyLessonVideo(path, file, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", consolePath(path));
    const headers = authHeaders();
    Object.entries(headers).forEach(([key, value]) => {
      if (value) xhr.setRequestHeader(key, value);
    });
    xhr.upload.onprogress = (event) => {
      if (onProgress && event.lengthComputable) onProgress(event.loaded, event.total);
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try { resolve(JSON.parse(xhr.responseText)); } catch { resolve(null); }
        return;
      }
      reject(new Error(`Upload failed (${xhr.status}).`));
    };
    xhr.onerror = () => reject(new Error("Upload failed."));
    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  });
}

function videoResume(lessonId, file) {
  try {
    const saved = JSON.parse(sessionStorage.getItem(`axcion-lesson-video:${lessonId}`) || "null");
    if (saved && saved.filename === file.name && saved.byteSize === file.size
        && saved.key && saved.uploadId) return saved;
  } catch { /* a bad resume record is the same as no resume */ }
  return null;
}

export async function uploadLessonVideo(courseId, lessonId, file, onProgress) {
  const base = `/courses/${courseId}/lessons/${lessonId}/video`;
  const saved = videoResume(lessonId, file);
  const start = (resume) => consoleSend("POST", `${base}/uploads`, {
    filename: file.name,
    content_type: file.type || "application/octet-stream",
    byte_size: file.size,
    ...(resume ? { resume: { key: resume.key, upload_id: resume.uploadId } } : {}),
  });
  let init;
  try {
    init = await start(saved);
  } catch (err) {
    if (saved && err.status === 409) {
      sessionStorage.removeItem(`axcion-lesson-video:${lessonId}`);
      init = await start(null);
    } else {
      throw err;
    }
  }
  if (init.mode === "proxy") {
    return proxyLessonVideo(`${base}/file`, file, onProgress);
  }
  if (init.mode === "put") {
    await putBytes(init.url, file, init.headers, onProgress);
    return consoleSend("POST", `${base}/uploads/complete`, { key: init.key, filename: file.name });
  }
  const record = {
    filename: file.name,
    byteSize: file.size,
    key: init.key,
    uploadId: init.upload_id,
    etags: (saved && saved.key === init.key && saved.etags) || {},
  };
  sessionStorage.setItem(`axcion-lesson-video:${lessonId}`, JSON.stringify(record));
  const parts = [];
  let sent = 0;
  for (const part of init.parts || []) {
    let etag = record.etags[part.number];
    if (!etag) {
      const blob = file.slice(part.start, part.end);
      etag = await putBytes(part.url, blob, {}, (loaded) => {
        if (onProgress) onProgress(sent + loaded, file.size);
      });
      if (!etag) {
        throw new Error("The bucket did not return an ETag. Its CORS policy must expose ETag.");
      }
      record.etags[part.number] = etag;
      sessionStorage.setItem(`axcion-lesson-video:${lessonId}`, JSON.stringify(record));
    }
    sent += part.end - part.start;
    if (onProgress) onProgress(Math.min(sent, file.size), file.size);
    parts.push({ number: part.number, etag });
  }
  const done = await consoleSend("POST", `${base}/uploads/complete`, {
    key: init.key, upload_id: init.upload_id, parts, filename: file.name,
  });
  sessionStorage.removeItem(`axcion-lesson-video:${lessonId}`);
  return done;
}
export const createSection = (courseId, body) => consoleSend("POST", `/courses/${courseId}/sections`, body);
export const patchSection = (courseId, sectionId, body) => consoleSend("PATCH", `/courses/${courseId}/sections/${sectionId}`, body);
export const deleteSection = (courseId, sectionId) => consoleSend("DELETE", `/courses/${courseId}/sections/${sectionId}`);
export const putSectionOrder = (courseId, body) => consoleSend("PUT", `/courses/${courseId}/sections/order`, body);
/* Multipart, like every other upload here: the image is bytes, and `alt` travels with them so
   the server can refuse an unlabelled one in the same request rather than after the fact. */
export const postLessonImage = (courseId, lessonId, fields) =>
  consoleUpload(`/courses/${courseId}/lessons/${lessonId}/images`, fields);
export const getSopCategories = () => consoleGet("/sop-categories");
export const createSopCategory = (body) => consoleSend("POST", "/sop-categories", body);
export const patchSopCategory = (categoryId, body) => consoleSend("PATCH", `/sop-categories/${categoryId}`, body);
export const deleteSopCategory = (categoryId) => consoleSend("DELETE", `/sop-categories/${categoryId}`);
export const putSopCategoryOrder = (body) => consoleSend("PUT", "/sop-categories/order", body);
export const getSops = (includeArchived) => consoleGet(query("/sops", { include_archived: includeArchived || undefined }));
export const getSop = (sopId) => consoleGet(`/sops/${sopId}`);
export const createSop = (body) => consoleSend("POST", "/sops", body);
export const patchSop = (sopId, body) => consoleSend("PATCH", `/sops/${sopId}`, body);
export const deleteSop = (sopId) => consoleSend("DELETE", `/sops/${sopId}`);
export const getSopVersions = (sopId) => consoleGet(`/sops/${sopId}/versions`);
export const putSopBody = (sopId, body) => consoleSend("PUT", `/sops/${sopId}/body`, { body });
export const draftSopBody = (sopId, text) => consoleSend("POST", `/sops/${sopId}/draft`, { text });
export const reviewSop = (sopId, body) => consoleSend("POST", `/sops/${sopId}/review`, body || {});
export const restoreSop = (sopId) => consoleSend("POST", `/sops/${sopId}/restore`);
export const setCurrentSopVersion = (sopId, versionId) =>
  consoleSend("POST", `/sops/${sopId}/versions/${versionId}/current`);
export const getSopReaders = (sopId) => consoleGet(`/sops/${sopId}/acknowledgements`);
export const getSopSuggestions = (sopId) => consoleGet(`/sops/${sopId}/suggestions`);
export const patchSopSuggestion = (suggestionId, body) =>
  consoleSend("PATCH", `/sop-suggestions/${suggestionId}`, body);
// A revision of the written procedure: a label and no file (services/sop_library).
export const reviseSop = (sopId, versionLabel) =>
  consoleUpload(`/sops/${sopId}/versions`, { version_label: versionLabel });
export const uploadSopVersion = (sopId, versionLabel, file) => (
  consoleUpload(`/sops/${sopId}/versions`, { version_label: versionLabel, file })
);
export async function downloadSopVersion(sopId, versionId) {
  const res = await fetch(consolePath(`/sops/${sopId}/versions/${versionId}/download`), {
    headers: authHeaders(),
  });
  if (!res.ok) await throwFor(res);
  return res.blob();
}
export async function downloadMarketingAttachment(requestId, attachmentId) {
  // An authenticated fetch, not an <a href>: a bare link carries no Authorization header and
  // would 401. Same shape as downloadSopVersion, which solved this first.
  const res = await fetch(
    consolePath(`/marketing/requests/${requestId}/attachments/${attachmentId}`),
    { headers: authHeaders() });
  if (!res.ok) await throwFor(res);
  return res.blob();
}
export const getPages = () => consoleGet("/pages");
export const getPage = (pageId) => consoleGet(`/pages/${pageId}`);
export const createPage = (body) => consoleSend("POST", "/pages", body);
export const patchPage = (pageId, body) => consoleSend("PATCH", `/pages/${pageId}`, body);
export const deletePage = (pageId) => consoleSend("DELETE", `/pages/${pageId}`);
export const createPageSection = (pageId, body) =>
  consoleSend("POST", `/pages/${pageId}/sections`, body);
export const patchPageSection = (pageId, sectionId, body) =>
  consoleSend("PATCH", `/pages/${pageId}/sections/${sectionId}`, body);
export const deletePageSection = (pageId, sectionId) =>
  consoleSend("DELETE", `/pages/${pageId}/sections/${sectionId}`);
export const getWtdLists = () => consoleGet("/wtd-lists");
export const patchWtdList = (listId, body) => consoleSend("PATCH", `/wtd-lists/${listId}`, body);
export const putWtdOrder = (body) => consoleSend("PUT", "/wtd-lists/order", body);
export const createWtdList = (body) => consoleSend("POST", "/wtd-lists", body);
export const getFubSmartLists = () => consoleGet("/fub-smart-lists");
export const getFollowUpSettings = () => consoleGet("/follow-ups");
export const patchFollowUpSettings = (body) => consoleSend("PATCH", "/follow-ups", body);
export const deleteWtdList = (listId) => consoleSend("DELETE", `/wtd-lists/${listId}`);
export const getWtdPlaybook = () => consoleGet("/wtd/playbook");
export const patchWtdPlaybook = (body) => consoleSend("PATCH", "/wtd/playbook", body);
export const getWtdScripts = () => consoleGet("/wtd/scripts");
export const createWtdScript = (body) => consoleSend("POST", "/wtd/scripts", body);
export const patchWtdScript = (scriptId, body) => consoleSend("PATCH", `/wtd/scripts/${scriptId}`, body);
export const deleteWtdScript = (scriptId) => consoleSend("DELETE", `/wtd/scripts/${scriptId}`);
export const putWtdScriptOrder = (body) => consoleSend("PUT", "/wtd/scripts/order", body);
export const checkWtdLists = () => consoleGet("/wtd/lists/check");
export const exportWtdPlaybook = () => consoleGet("/wtd/export");
export const importWtdPlaybook = (body) => consoleSend("POST", "/wtd/import", body);
export const getWtdPeople = () => consoleGet("/wtd/people");
export const getDirectory = () => consoleGet("/directory");
export const patchDirectory = (body) => consoleSend("PATCH", "/directory", body);
export const putLeadershipOrder = (body) => consoleSend("PUT", "/directory/leadership/order", body);
export const uploadMemberPhoto = (memberId, file) => consoleUpload(`/members/${memberId}/photo`, { file });
export const deleteMemberPhoto = (memberId) => consoleSend("DELETE", `/members/${memberId}/photo`);
// An authenticated fetch for the preview: an <img src> sends no Authorization header.
export async function getMemberPhoto(memberId) {
  const res = await fetch(consolePath(`/members/${memberId}/photo`), { headers: authHeaders() });
  if (!res.ok) await throwFor(res);
  return res.blob();
}
export const getCrmAgents = (source) => consoleGet(query("/crm-agents", { source }));
export const getTiles = () => consoleGet("/tiles");
export const createTile = (body) => consoleSend("POST", "/tiles", body);
export const patchTile = (tileId, body) => consoleSend("PATCH", `/tiles/${tileId}`, body);
export const deleteTile = (tileId) => consoleSend("DELETE", `/tiles/${tileId}`);
export const putTileRoles = (tileId, body) => consoleSend("PUT", `/tiles/${tileId}/roles`, body);
export const putTileOrder = (body) => consoleSend("PUT", "/tiles/order", body);
export const getLeadershipPosts = () => consoleGet("/leadership-posts");
export const createLeadershipPost = (body) => consoleSend("POST", "/leadership-posts", body);
export const patchLeadershipPost = (postId, body) => consoleSend("PATCH", `/leadership-posts/${postId}`, body);
export const getCalendarCategories = () => consoleGet("/calendar-categories");
export const createCalendarCategory = (body) => consoleSend("POST", "/calendar-categories", body);
export const patchCalendarCategory = (categoryId, body) => consoleSend("PATCH", `/calendar-categories/${categoryId}`, body);
export const deleteCalendarCategory = (categoryId) => consoleSend("DELETE", `/calendar-categories/${categoryId}`);
export const getGoogleSignin = () => consoleGet("/google-signin");
export const patchGoogleSignin = (body) => consoleSend("PATCH", "/google-signin", body);
export const getIntegrations = () => consoleGet("/integrations");
export const patchIntegration = (integrationId, body) => consoleSend("PATCH", `/integrations/${integrationId}`, body);
export const connectIntegration = (integrationId, body) => consoleSend("POST", `/integrations/${integrationId}/connect`, body);
export const testIntegration = (integrationId) => consoleSend("POST", `/integrations/${integrationId}/test`);
export const getAi = () => consoleGet("/ai");
export const patchAiSettings = (body) => consoleSend("PATCH", "/ai/settings", body);
export const patchAiSource = (sourceId, body) => consoleSend("PATCH", `/ai/sources/${sourceId}`, body);
export const getAiQuestions = () => consoleGet("/ai/questions");
export const getContentGaps = () => consoleGet("/content-gaps");
export const patchContentGap = (gapId, body) => consoleSend("PATCH", `/content-gaps/${gapId}`, body);
export const getSetupTasks = () => consoleGet("/setup-tasks");
export const patchSetupTask = (key, body) => consoleSend("PATCH", `/setup-tasks/${key}`, body);
export const getPendingChanges = () => consoleGet("/publish/pending");
export const publishChanges = (body) => consoleSend("POST", "/publish", body || {});
export const discardChanges = () => consoleSend("POST", "/publish/discard");
export const getPublishBatches = () => consoleGet("/publish/batches");
export const rollbackPublishBatch = (batchId) => consoleSend("POST", `/publish/batches/${batchId}/rollback`);
export const getAudit = (params) => consoleGet(query("/audit", params));
export const getPreview = (role) => consoleGet(query("/preview", { role }));
