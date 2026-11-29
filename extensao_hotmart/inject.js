// Main World Hook for Hotmart Club - Runs in page context to intercept XHR/Fetch responses & Downloads

(function () {
  console.log("[Hotmart Hook] Interceptor iniciado no contexto da página.");

  let lastAuthToken = "";
  let isAutoCollecting = false;

  window.addEventListener("message", (event) => {
    if (event.data && event.data.type === "SET_AUTO_COLLECTING_MODE") {
      isAutoCollecting = !!event.data.value;
    }
  });

  function getStoredToken() {
    if (lastAuthToken) return lastAuthToken;
    try {
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i);
        const v = localStorage.getItem(k);
        if (v && v.startsWith("ey") && v.length > 50) return v;
        if (v && v.includes("Bearer ")) {
          const match = v.match(/Bearer\s+([a-zA-Z0-9._-]+)/);
          if (match) return match[1];
        }
        if (v && v.includes('"token":"ey')) {
          try {
            const j = JSON.parse(v);
            if (j.token || j.access_token) return j.token || j.access_token;
          } catch (e) {}
        }
      }
    } catch (e) {}
    return "";
  }

  function getSubdomain() {
    const match = window.location.pathname.match(/\/club\/([a-zA-Z0-9_-]+)/);
    if (match) return match[1];
    const hostMatch = window.location.hostname.match(/^([a-zA-Z0-9_-]+)\.club\.hotmart\.com$/);
    if (hostMatch) return hostMatch[1];
    return "";
  }

  function extractFilenameFromUrl(url, fallback) {
    if (!url) return fallback || "material.pdf";
    try {
      const match = url.match(/filename(?:%3D|=)([^&;]+)/i);
      if (match) {
        const decoded = decodeURIComponent(decodeURIComponent(match[1].replace(/["']/g, "")));
        if (decoded && decoded.length > 2 && decoded.includes(".")) return decoded;
      }
      const pathname = new URL(url).pathname;
      const basename = pathname.split("/").pop();
      if (basename && basename.length > 2 && basename.includes(".") && !basename.includes("download") && !basename.includes("attachment")) {
        const decoded = decodeURIComponent(basename);
        if (decoded && decoded.length > 2) return decoded;
      }
    } catch (e) {}
    return fallback || "material.pdf";
  }

  // 1. Hook no clique de Links <a> para capturar URLs de download de materiais
  const origAnchorClick = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    const href = this.href || this.getAttribute("href") || "";
    const dlAttr = this.getAttribute("download") || this.download || this.innerText || "";
    
    const isAttachmentUrl = (href.includes("/attachment/") && href.includes("/download")) ||
                            (href.includes(".pdf") && !href.includes("manifest")) ||
                            (href.includes(".zip") && !href.includes("manifest")) ||
                            (href.includes(".rar") && !href.includes("manifest")) ||
                            (href.includes(".xlsx") && !href.includes("manifest")) ||
                            (href.includes(".docx") && !href.includes("manifest")) ||
                            href.includes("vod-akm.play.hotmart.com") ||
                            href.includes("hotmart-club-files") ||
                            href.includes("s3.amazonaws.com");

    if (isAttachmentUrl) {
      const realName = extractFilenameFromUrl(href, dlAttr);
      console.log("[Hotmart Hook] Link de download interceptado:", realName, href);
      window.postMessage({
        type: "HOTMART_ATTACHMENT_DIRECT_URL",
        url: href,
        fileName: realName
      }, "*");

      // Se o robô de coleta automática estiver rodando, cancela o download nativo do navegador
      if (isAutoCollecting) {
        return;
      }
    }
    return origAnchorClick.apply(this, arguments);
  };

  // 2. Hook no window.open para capturar downloads que abrem nova aba
  const origWindowOpen = window.open;
  window.open = function (url, target, features) {
    if (typeof url === "string") {
      const isAttachmentUrl = (url.includes("/attachment/") && url.includes("/download")) ||
                              url.includes(".pdf") || url.includes(".zip") || url.includes(".docx") || url.includes(".xlsx") ||
                              url.includes("vod-akm.play.hotmart.com") || url.includes("hotmart-club-files") || url.includes("s3.amazonaws.com");

      if (isAttachmentUrl) {
        const realName = extractFilenameFromUrl(url, "material.pdf");
        console.log("[Hotmart Hook] window.open interceptado:", realName, url);
        window.postMessage({
          type: "HOTMART_ATTACHMENT_DIRECT_URL",
          url: url,
          fileName: realName
        }, "*");

        if (isAutoCollecting) {
          return null;
        }
      }
    }
    return origWindowOpen.apply(this, arguments);
  };

  // 3. Resolve URL de download via API
  async function resolveDownloadUrl(fileId) {
    if (!fileId) return "";
    const token = getStoredToken();
    const sub = getSubdomain();

    const headers = {
      'Accept': 'application/json, text/plain, */*'
    };
    if (token) {
      headers['Authorization'] = token.startsWith("Bearer ") ? token : `Bearer ${token}`;
    }
    if (sub) {
      headers['Club'] = sub;
    }

    const endpoints = [
      `https://api-club.hotmart.com/hot-club-api/rest/v3/attachment/${fileId}/download`,
      `/hot-club-api/rest/v3/attachment/${fileId}/download`,
      `https://${sub}.club.hotmart.com/hot-club-api/rest/v3/attachment/${fileId}/download`
    ];

    for (const ep of endpoints) {
      try {
        const res = await fetch(ep, { headers, credentials: 'include' });
        if (res.ok) {
          const json = await res.json();
          const dlUrl = json.directDownloadUrl || json.downloadUrl || json.url || "";
          if (dlUrl && dlUrl.startsWith("http")) return dlUrl;
        }
      } catch (e) {}
    }
    return "";
  }

  async function enrichAttachments(attachments) {
    if (!Array.isArray(attachments) || attachments.length === 0) return [];
    const enriched = [];
    for (const att of attachments) {
      const fileId = att.fileMembershipId || att.id || att.fileId || null;
      let directUrl = att.directDownloadUrl || att.downloadUrl || att.url || "";

      if (fileId && (!directUrl || !directUrl.startsWith("http"))) {
        const resolved = await resolveDownloadUrl(fileId);
        if (resolved) directUrl = resolved;
      }

      enriched.push({
        fileName: att.fileName || att.name || att.title || "material.pdf",
        fileMembershipId: fileId,
        url: directUrl
      });
    }
    return enriched;
  }

  async function checkNextData() {
    try {
      const nextDataEl = document.getElementById("__NEXT_DATA__");
      if (nextDataEl && nextDataEl.textContent) {
        const nextData = JSON.parse(nextDataEl.textContent);
        const pageProps = nextData?.props?.pageProps;
        const pageData = pageProps?.page || pageProps?.lesson || pageProps?.content;
        if (pageData) {
          const hashMatch = window.location.pathname.match(/\/content\/([a-zA-Z0-9_-]+)/);
          const hash = pageData.hash || pageData.id || (hashMatch ? hashMatch[1] : "");
          let atts = pageData.attachments || [];
          if (atts.length > 0) {
            atts = await enrichAttachments(atts);
          }
          if (atts.length > 0 || pageData.content) {
            window.postMessage({
              type: "HOTMART_INTERCEPTED_LESSON_CONTENT",
              hash: hash,
              content: pageData.content || "",
              attachments: atts,
              sourceUrl: window.location.href
            }, "*");
          }
        }
      }
    } catch (e) {}
  }

  async function checkAndEmit(data, sourceUrl) {
    if (!data) return;

    try {
      // Caso 1: Módulos / Navegação do curso
      if (Array.isArray(data) && data.length > 0 && (data[0].pages || data[0].lessons || data[0].name)) {
        window.postMessage({
          type: "HOTMART_INTERCEPTED_NAVIGATION",
          data: { modules: data },
          sourceUrl: sourceUrl
        }, "*");
        return;
      }

      if (data.modules && Array.isArray(data.modules)) {
        window.postMessage({
          type: "HOTMART_INTERCEPTED_NAVIGATION",
          data: data,
          sourceUrl: sourceUrl
        }, "*");
        return;
      }

      if (data.navigation && (data.navigation.modules || Array.isArray(data.navigation))) {
        window.postMessage({
          type: "HOTMART_INTERCEPTED_NAVIGATION",
          data: data.navigation,
          sourceUrl: sourceUrl
        }, "*");
        return;
      }

      if (data.product && (data.product.modules || data.product.navigation)) {
        window.postMessage({
          type: "HOTMART_INTERCEPTED_NAVIGATION",
          data: {
            courseName: data.product.name,
            modules: data.product.modules || data.product.navigation?.modules || []
          },
          sourceUrl: sourceUrl
        }, "*");
        return;
      }

      // Caso 2: Conteúdo / Descrição / Anexos de aula
      let attachments = data.attachments || data.page?.attachments || data.data?.attachments || data.lesson?.attachments || [];
      const contentStr = data.content || data.page?.content || data.data?.content || data.lesson?.content || "";
      const hashMatch = (sourceUrl || "").match(/\/page\/([a-zA-Z0-9_-]+)/) || 
                         (sourceUrl || "").match(/\/content\/([a-zA-Z0-9_-]+)/) || 
                         window.location.pathname.match(/\/content\/([a-zA-Z0-9_-]+)/);
      const hash = data.hash || data.id || data.pageHash || (hashMatch ? hashMatch[1] : "");

      if (Array.isArray(attachments) && attachments.length > 0) {
        attachments = await enrichAttachments(attachments);
      }

      if (contentStr || (attachments && attachments.length > 0)) {
        window.postMessage({
          type: "HOTMART_INTERCEPTED_LESSON_CONTENT",
          hash: hash,
          content: contentStr,
          attachments: attachments,
          sourceUrl: sourceUrl
        }, "*");
      }

      // Caso 3: Resposta direta de download de anexo
      if (data.directDownloadUrl || data.downloadUrl) {
        window.postMessage({
          type: "HOTMART_ATTACHMENT_DIRECT_URL",
          url: data.directDownloadUrl || data.downloadUrl,
          sourceUrl: sourceUrl
        }, "*");
      }
    } catch (e) {
      console.warn("[Hotmart Hook] Erro ao processar payload:", e);
    }
  }

  // 4. Hook no window.fetch
  const origFetch = window.fetch;
  window.fetch = async function (...args) {
    try {
      const headers = args[1]?.headers;
      if (headers) {
        let auth = null;
        if (typeof headers.get === "function") {
          auth = headers.get("Authorization") || headers.get("authorization");
        } else if (typeof headers === "object") {
          auth = headers["Authorization"] || headers["authorization"];
        }
        if (auth && auth.startsWith("Bearer ")) lastAuthToken = auth.substring(7).trim();
      }
    } catch (e) {}

    const url = typeof args[0] === 'string' ? args[0] : (args[0]?.url || '');
    const response = await origFetch.apply(this, args);

    try {
      const clone = response.clone();
      clone.json().then((json) => {
        checkAndEmit(json, url);
      }).catch(() => {});
    } catch (e) {}

    return response;
  };

  // 5. Hook no XMLHttpRequest
  const origOpen = XMLHttpRequest.prototype.open;
  const origSend = XMLHttpRequest.prototype.send;
  const origSetHeader = XMLHttpRequest.prototype.setRequestHeader;

  XMLHttpRequest.prototype.setRequestHeader = function (header, value) {
    if (header && header.toLowerCase() === "authorization" && value) {
      if (value.startsWith("Bearer ") || value.startsWith("bearer ")) {
        lastAuthToken = value.substring(7).trim();
      } else if (value.length > 30) {
        lastAuthToken = value.trim();
      }
    }
    return origSetHeader.apply(this, arguments);
  };

  XMLHttpRequest.prototype.open = function (method, url) {
    this._reqUrl = url;
    return origOpen.apply(this, arguments);
  };

  XMLHttpRequest.prototype.send = function () {
    this.addEventListener("load", function () {
      try {
        if (this.responseText && (this.responseText.startsWith("{") || this.responseText.startsWith("["))) {
          const json = JSON.parse(this.responseText);
          checkAndEmit(json, this._reqUrl);
        }
      } catch (e) {}
    });
    return origSend.apply(this, arguments);
  };

  setTimeout(checkNextData, 1000);
})();
