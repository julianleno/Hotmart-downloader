// Background service worker for Hotmart Token & Video Grabber

chrome.runtime.onInstalled.addListener(() => {
  console.log("Hotmart Token & Video Grabber instalado.");
  chrome.storage.local.set({ isCapturing: true, activeLessonHash: null }, () => {
    updateBadge(true, false, 0);
  });
});

function updateBadge(isCapturing, hasToken, videoCount) {
  if (videoCount > 0) {
    chrome.action.setBadgeText({ text: String(videoCount) });
    chrome.action.setBadgeBackgroundColor({ color: "#3b82f6" }); // azul vídeo
  } else if (hasToken) {
    chrome.action.setBadgeText({ text: "✓" });
    chrome.action.setBadgeBackgroundColor({ color: "#10b981" }); // verde
  } else if (isCapturing) {
    chrome.action.setBadgeText({ text: "ON" });
    chrome.action.setBadgeBackgroundColor({ color: "#ff5722" }); // laranja ativo
  } else {
    chrome.action.setBadgeText({ text: "OFF" });
    chrome.action.setBadgeBackgroundColor({ color: "#64748b" }); // cinza inativo
  }
}

// Intercepta requisições de download de anexos/PDFs e vincula à aula ativa
chrome.webRequest.onBeforeRequest.addListener(
  (details) => {
    const url = details.url || "";
    const isAttachmentUrl = (url.includes("/attachment/") && url.includes("/download")) || 
                            (url.includes(".pdf") && !url.includes("manifest")) || 
                            (url.includes(".zip") && !url.includes("manifest"));

    if (isAttachmentUrl && !url.includes(".m3u8")) {
      chrome.storage.local.get(["activeLessonHash", "courseStructure"], (result) => {
        if (result.activeLessonHash && result.courseStructure && Array.isArray(result.courseStructure.modules)) {
          let updated = false;
          for (const mod of result.courseStructure.modules) {
            for (const lesson of mod.lessons || []) {
              if (lesson.hash === result.activeLessonHash || lesson.url?.includes(result.activeLessonHash)) {
                if (!Array.isArray(lesson.attachments)) lesson.attachments = [];
                const emptyAtt = lesson.attachments.find(a => !a.url || a.url === "");
                if (emptyAtt) {
                  emptyAtt.url = url;
                  updated = true;
                } else if (!lesson.attachments.some(a => a.url === url)) {
                  lesson.attachments.push({
                    fileName: "material.pdf",
                    url: url
                  });
                  updated = true;
                }
              }
            }
          }
          if (updated) {
            chrome.storage.local.set({ courseStructure: result.courseStructure });
          }
        }
      });
    }
  },
  {
    urls: [
      "*://*.hotmart.com/*",
      "*://*.play.hotmart.com/*",
      "*://*.cloudfront.net/*",
      "*://*.akamaized.net/*",
      "*://*.amazonaws.com/*"
    ]
  }
);

// Intercepta requisições enviadas para capturar Token, Subdomínio e URLs .m3u8 de cada aula
chrome.webRequest.onBeforeSendHeaders.addListener(
  (details) => {
    chrome.storage.local.get(
      ["isCapturing", "token", "subdomain", "subdomainsList", "m3u8Url", "activeLessonHash", "courseStructure"],
      (result) => {
        const updateData = {};
        const url = details.url || "";

        // 1. Captura streams de VÍDEO .m3u8 (ignora legendas textstream e áudios avulsos)
        const isSubtitle = url.includes("textstream") || url.includes("subtitle") || url.includes("caption") || url.includes("vtt");
        const isAudioOnly = url.includes("audio=") || url.includes("audio_") || url.includes("audiostream");
        const isVideoPlaylist = url.includes(".m3u8") && !isSubtitle && !isAudioOnly;

        if (isVideoPlaylist) {
          updateData.m3u8Url = url;
          updateData.lastVideoUpdated = new Date().toLocaleString("pt-BR");

          // Associa o m3u8 de vídeo à aula ativa ou por mediaCode
          if (result.courseStructure && Array.isArray(result.courseStructure.modules)) {
            const mediaMatch = url.match(/\/video\/([a-zA-Z0-9_-]+)\//);
            const mediaCode = mediaMatch ? mediaMatch[1] : null;
            let matched = false;

            for (const mod of result.courseStructure.modules) {
              for (const lesson of mod.lessons || []) {
                const isCurrentActive = result.activeLessonHash && (lesson.hash === result.activeLessonHash || lesson.url.includes(result.activeLessonHash));
                const isMediaCodeMatch = mediaCode && lesson.mediaCode === mediaCode;

                if (isCurrentActive || isMediaCodeMatch) {
                  // Só substitui se a URL anterior era vazia ou de legenda
                  if (!lesson.m3u8Url || lesson.m3u8Url.includes("textstream") || url.includes("master")) {
                    lesson.m3u8Url = url;
                    matched = true;
                    console.log(`[Hotmart Grabber] Vídeo master vinculado à aula: ${lesson.title}`);
                  }
                }
              }
            }

            // Se nenhuma aula estava ativa, vincula à primeira sem m3u8 válido
            if (!matched && result.activeLessonHash) {
              for (const mod of result.courseStructure.modules) {
                for (const lesson of mod.lessons || []) {
                  if (!lesson.m3u8Url || lesson.m3u8Url.includes("textstream")) {
                    lesson.m3u8Url = url;
                    matched = true;
                    break;
                  }
                }
                if (matched) break;
              }
            }

            updateData.courseStructure = result.courseStructure;
          }
        }

        // 2. Captura headers de autenticação
        if (details.requestHeaders) {
          for (const header of details.requestHeaders) {
            const name = header.name.toLowerCase();
            if (name === "authorization" && header.value) {
              let detectedToken = null;
              if (header.value.startsWith("Bearer ") || header.value.startsWith("bearer ")) {
                detectedToken = header.value.substring(7).trim();
              } else if (header.value.length > 30) {
                detectedToken = header.value.trim();
              }
              if (detectedToken && detectedToken !== result.token) {
                updateData.token = detectedToken;
                updateData.lastUpdated = new Date().toLocaleString("pt-BR");
              }
            }
            if (name === "club" && header.value) {
              const detectedClub = header.value.trim();
              if (detectedClub !== result.subdomain) {
                updateData.subdomain = detectedClub;
                const list = result.subdomainsList || [];
                if (!list.includes(detectedClub)) {
                  list.push(detectedClub);
                  updateData.subdomainsList = list;
                }
              }
            }
          }
        }

        if (Object.keys(updateData).length > 0) {
          chrome.storage.local.set(updateData, () => {
            let countVideos = 0;
            const cs = updateData.courseStructure || result.courseStructure;
            if (cs && cs.modules) {
              cs.modules.forEach(m => (m.lessons || []).forEach(l => { if (l.m3u8Url) countVideos++; }));
            }
            updateBadge(true, !!(updateData.token || result.token), countVideos);
          });
        }
      }
    );
  },
  {
    urls: [
      "*://*.hotmart.com/*",
      "*://*.sparkleapp.com.br/*",
      "*://*.cloudfront.net/*",
      "*://*.akamaized.net/*",
      "*://*.hotmart.host/*"
    ]
  },
  ["requestHeaders", "extraHeaders"]
);

// Mensagens
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.type === "SET_CAPTURING") {
    const isCapturing = !!message.isCapturing;
    chrome.storage.local.get(["token", "courseStructure"], (res) => {
      chrome.storage.local.set({ isCapturing }, () => {
        let countVideos = 0;
        if (res.courseStructure && res.courseStructure.modules) {
          res.courseStructure.modules.forEach(m => (m.lessons || []).forEach(l => { if (l.m3u8Url) countVideos++; }));
        }
        updateBadge(isCapturing, !!res.token, countVideos);
        sendResponse({ success: true, isCapturing });
      });
    });
    return true;
  }

  if (message.type === "SET_ACTIVE_LESSON") {
    chrome.storage.local.set({ activeLessonHash: message.hash }, () => {
      sendResponse({ success: true });
    });
    return true;
  }

  if (message.type === "SAVE_HOTMART_DATA") {
    chrome.storage.local.get(["isCapturing", "subdomainsList", "courseStructure"], (result) => {
      if (!result.isCapturing) {
        sendResponse({ success: false, reason: "Captura desativada" });
        return;
      }

      const list = result.subdomainsList || [];
      if (message.subdomain && !list.includes(message.subdomain)) {
        list.push(message.subdomain);
      }

      const toSave = {
        token: message.token || undefined,
        subdomain: message.subdomain || undefined,
        lessonTitle: message.lessonTitle || undefined,
        subdomainsList: list,
        lastUpdated: new Date().toLocaleString("pt-BR")
      };

      if (message.courseStructure) {
        // Preserva m3u8Urls já capturados
        if (result.courseStructure && result.courseStructure.modules) {
          const m3u8Map = new Map();
          result.courseStructure.modules.forEach(m => (m.lessons || []).forEach(l => {
            if (l.m3u8Url) m3u8Map.set(l.hash || l.title, l.m3u8Url);
          }));

          message.courseStructure.modules.forEach(m => (m.lessons || []).forEach(l => {
            if (!l.m3u8Url && m3u8Map.has(l.hash || l.title)) {
              l.m3u8Url = m3u8Map.get(l.hash || l.title);
            }
          }));
        }
        toSave.courseStructure = message.courseStructure;
      }

      Object.keys(toSave).forEach((k) => toSave[k] === undefined && delete toSave[k]);

      chrome.storage.local.set(toSave, () => {
        let countVideos = 0;
        const cs = toSave.courseStructure || result.courseStructure;
        if (cs && cs.modules) {
          cs.modules.forEach(m => (m.lessons || []).forEach(l => { if (l.m3u8Url) countVideos++; }));
        }
        updateBadge(true, true, countVideos);
        sendResponse({ success: true });
      });
    });
    return true;
  }

  if (message.type === "CLEAR_DATA") {
    chrome.storage.local.clear(() => {
      chrome.storage.local.set({ isCapturing: false, activeLessonHash: null }, () => {
        updateBadge(false, false, 0);
        sendResponse({ success: true });
      });
    });
    return true;
  }
});

// Hot Downloader: todo login novo vai para o painel. O painel só aceita se for mais novo que o atual
// e, se o download tinha parado por login vencido, continua sozinho.
chrome.storage.onChanged.addListener((changes, area) => {
  if (area !== "local" || !changes.token || !changes.token.newValue) return;
  fetch("http://127.0.0.1:8765/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token: changes.token.newValue })
  }).catch(() => {}); // painel desligado: tudo bem, o curso enviado depois já leva o login
});
