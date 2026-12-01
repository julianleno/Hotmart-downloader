// Content Script for Hotmart Token & Video Grabber

(function () {
  console.log("[Hotmart Content Script] Inicializado.");

  let isAutoCollecting = false;

  // Link para fora da Hotmart (Google Docs, Drive...) tira a aba do curso e mata o robô: não clicar, só registrar o href
  function leavesPage(el) {
    const a = el.closest("a[href]");
    return !!a && /^https?:/i.test(a.href) && new URL(a.href).hostname !== window.location.hostname;
  }

  function extractSubdomainFromUrl() {
    const url = window.location.href;
    const clubMatch = url.match(/\/club\/([a-zA-Z0-9_-]+)/i);
    if (clubMatch && clubMatch[1]) return clubMatch[1];

    const subMatch = window.location.hostname.match(/^([a-zA-Z0-9_-]+)\.club\.hotmart\.com$/i);
    if (subMatch && subMatch[1] && subMatch[1] !== "api") return subMatch[1];
    return null;
  }

  function extractCourseName() {
    try {
      const el = document.querySelector("[data-testid='header-title'], header h1, .header-title, [class*='ClubHeader'] h1");
      if (el && el.innerText.trim()) return sanitizeTitle(el.innerText.trim());
      const sub = extractSubdomainFromUrl();
      if (sub) return sub;
    } catch (e) {}
    return "Curso Hotmart";
  }

  function sanitizeTitle(str) {
    if (!str) return "";

    // 1. Normaliza quebras de linha e espaços múltiplos primeiro
    let cleaned = str.replace(/[\r\n\t\u00A0]+/g, " ");

    // 2. Remove timestamps com dois pontos (ex: 17:51 Aula, (03:27), 01:33:20)
    cleaned = cleaned.replace(/\(?\b\d{1,2}:\d{2}(?::\d{2})?\b\)?/gi, "");

    // 3. Remove durações de 3 a 4 dígitos no início (ex: 1751, 0327, 0133)
    cleaned = cleaned.replace(/^\s*\d{3,4}\s*/, "");

    // 4. Remove sufixos de duração (ex: 15 min, 15m, 15 minutos)
    cleaned = cleaned.replace(/\b\d{1,3}\s*(min|mins|minutos|seg|s|h|horas)\b/gi, "");

    // 5. Remove status do player da Hotmart mesmo se estiver colado no texto
    cleaned = cleaned
      .replace(/(?:tocando\s*agora|reproduzindo\s*agora|playing\s*now|assistindo\s*agora|aula\s*atual|em\s*reprodu[çc][aã]o)\s*/gi, "")
      .replace(/(?:conclu[ií]do|assistido|completo|visto|n[aã]o\s*iniciado)\s*/gi, "");

    // 6. Remove símbolos de play/check/status
    cleaned = cleaned
      .replace(/^[▶►⏸✓✔•\s|–-]+/, "")
      .replace(/[▶►⏸✓✔•\s|–-]+$/, "");

    // 7. Remove caracteres proibidos no sistema de arquivos
    cleaned = cleaned
      .replace(/[<>:"/\\|?*\x00-\x1F]/g, "")
      .replace(/\s+/g, " ")
      .trim();

    // Se sobrou apenas pontuação no início/fim, limpa
    cleaned = cleaned.replace(/^[-–—:]+/, "").replace(/[-–—:]+$/, "").trim();

    return cleaned;
  }

  function extractActivePageLessonTitle() {
    try {
      const selectors = [
        "main h1", "[data-testid*='lesson-title']",
        "[class*='lesson-title']", "[class*='LessonTitle']",
        "[class*='header-title']", "header h1", "h1"
      ];
      for (const sel of selectors) {
        // Ignora títulos da lista lateral (ex.: banner "Seu próximo aprendizado está aqui!")
        const el = Array.from(document.querySelectorAll(sel)).find(e => !e.closest("aside, nav"));
        if (el && el.innerText.trim()) {
          const t = sanitizeTitle(el.innerText);
          if (t && t.length > 2 && !t.toLowerCase().startsWith("módulo") && !t.toLowerCase().startsWith("curso")) {
            return t;
          }
        }
      }
    } catch (e) {}
    return "";
  }

  function extractCleanTitleFromLink(link, isCurrentPage = false) {
    try {
      if (!link) return "";

      // Se for a aula atualmente aberta na tela, verifica o H1 principal da página
      if (isCurrentPage) {
        const pageH1 = extractActivePageLessonTitle();
        if (pageH1 && pageH1.length > 2) {
          return pageH1;
        }
      }

      // 1. Tenta achar elemento de texto de título direto
      const titleEl = link.querySelector("[class*='title'], [class*='name'], [class*='lesson-title'], [class*='item-title'], h4, h5");
      if (titleEl && titleEl.innerText.trim()) {
        const candidate = sanitizeTitle(titleEl.innerText);
        if (candidate && candidate.length > 1) return candidate;
      }

      // 2. Clona e remove APENAS nós folha (sem filhos) que sejam badges de duração ou status
      const clone = link.cloneNode(true);
      clone.querySelectorAll("*").forEach((el) => {
        if (el.children.length === 0) {
          const t = (el.innerText || "").toLowerCase().trim();
          if (
            t === "tocando agora" || t === "reproduzindo agora" || t === "playing now" ||
            t === "concluído" || t === "concluido" || t === "assistido" || t === "não iniciado" ||
            /^\d{1,2}:\d{2}(:\d{2})?$/.test(t) || /^\d{1,3}\s*(min|m|s)$/.test(t)
          ) {
            el.remove();
          }
        }
      });

      const unwanted = clone.querySelectorAll(
        "[class*='duration'], [class*='time'], [class*='badge'], [class*='status'], [class*='progress'], [class*='icon'], [class*='tag'], svg, img, button"
      );
      unwanted.forEach(el => {
        if (el.children.length === 0 || !el.querySelector("[class*='title'], [class*='name']")) {
          el.remove();
        }
      });

      const cleaned = sanitizeTitle(clone.innerText || link.getAttribute("title") || "");
      if (cleaned && cleaned.length > 1) {
        return cleaned;
      }

      if (isCurrentPage) {
        return extractActivePageLessonTitle();
      }

      return sanitizeTitle(link.innerText || "");
    } catch (e) {
      return sanitizeTitle(link.innerText || "");
    }
  }

  function extractCurrentPageDescription() {
    try {
      const specificSelectors = [
        "[data-testid*='content-description']",
        "[data-testid*='lesson-content']",
        "[data-testid*='content-text']",
        "[class*='ContentText']",
        "[class*='LessonContent']",
        "[class*='lesson-content']",
        "[class*='lesson_content']",
        "[class*='HtmlContent']",
        "[class*='html-content']",
        "[class*='lesson-description']",
        "[class*='content-description']",
        "[class*='rich-text']",
        ".public-DraftEditor-content",
        "main article",
        "[role='main'] article"
      ];

      for (const sel of specificSelectors) {
        const el = document.querySelector(sel);
        if (el && el.innerText.trim().length > 3) {
          const txt = el.innerText.trim();
          if (!txt.startsWith("Módulo") && !txt.startsWith("MÓDULO") && txt.length > 5) {
            return txt;
          }
        }
      }

      const mainArea = document.querySelector("main, [role='main'], #main-content, .main-content") || document.body;
      if (mainArea) {
        const paragraphs = Array.from(mainArea.querySelectorAll("p, div[class*='text'], ul, ol, blockquote"));
        const textParts = [];
        paragraphs.forEach((p) => {
          if (p.closest("aside, nav, [class*='sidebar'], [class*='player'], [class*='header'], [class*='footer']")) {
            return;
          }
          const t = p.innerText.trim();
          if (t && t.length > 3 && !textParts.includes(t)) {
            textParts.push(t);
          }
        });
        if (textParts.length > 0) {
          return textParts.join("\n\n");
        }
      }
    } catch (e) {
      console.warn("[Hotmart Grabber] Erro ao extrair descrição:", e);
    }
    return "";
  }

  const FORBIDDEN_ATTACHMENT_NAMES = [
    "voltar", "back", "perfil", "profile", "logout", "sair", "home", 
    "início", "inicio", "compras", "painel", "certificados", "dashboard",
    "download", "baixar", "materiais", "material", "comentários", "comentarios",
    "avaliar", "avaliação", "avaliaçao", "ajuda", "suporte"
  ];

  function extractCurrentPageAttachments() {
    const attachments = [];
    try {
      // 1. Clica na aba 'Materiais' se ela existir e não estiver aberta
      const allButtons = Array.from(document.querySelectorAll("button, [role='tab'], a, div[role='tab']"));
      const matTab = allButtons.find((el) => {
        const txt = (el.innerText || "").toLowerCase().trim();
        return (txt.startsWith("materiais") || txt.startsWith("material") || txt.startsWith("anexos") || txt.startsWith("downloads")) && !leavesPage(el);
      });
      if (matTab && matTab.getAttribute("aria-selected") !== "true") {
        try { matTab.click(); } catch (e) {}
      }

      // 2. Busca links diretos de download ou anexos reais
      const links = document.querySelectorAll(
        "a[href*='attachment'], a[href*='download'], a[download], [data-testid*='attachment'] a, a[href$='.pdf'], a[href$='.zip'], a[href$='.rar'], a[href$='.docx'], a[href$='.xlsx'], [class*='attachment'] a, [class*='material'] a, a[href*='drive.google.com'], a[href*='docs.google.com']"
      );

      links.forEach((a) => {
        // Ignora links do menu lateral, header ou navegação
        if (a.closest("aside, nav, [class*='sidebar'], header, [class*='header'], [class*='breadcrumb']")) {
          return;
        }

        const href = a.getAttribute("href") || "";
        if (!href || href.startsWith("#") || href.startsWith("javascript:") || href.startsWith("/club/") || href.includes("/products/content/")) {
          return;
        }

        let name = a.getAttribute("download") || a.getAttribute("title") || a.innerText || "";
        if (!name || name.toLowerCase().trim() === "download" || name.toLowerCase().trim() === "baixar") {
          const parentRow = a.closest("[class*='row'], [class*='item'], [class*='card'], li, tr");
          if (parentRow) {
            const titleCandidate = parentRow.querySelector("[class*='name'], [class*='title'], [class*='text'], h4, h5, p, span, strong");
            if (titleCandidate && titleCandidate !== a) {
              name = titleCandidate.innerText.trim();
            }
          }
        }

        name = sanitizeTitle(name || "material.pdf");
        const lowerName = name.toLowerCase().trim();

        if (FORBIDDEN_ATTACHMENT_NAMES.some(f => lowerName === f || lowerName.startsWith(f + " "))) {
          return;
        }

        const fullUrl = href.startsWith("http") ? href : `${window.location.origin}${href}`;
        if (!attachments.some((item) => item.url === fullUrl || item.fileName === name)) {
          attachments.push({
            fileName: name.includes(".") ? name : `${name}.pdf`,
            url: fullUrl
          });
        }
      });
    } catch (e) {}
    return attachments;
  }

  function cleanModuleName(str, fallbackIndex = 1) {
    if (!str) return `Módulo ${String(fallbackIndex).padStart(2, '0')}`;
    let cleaned = str.replace(/[\r\n\t\u00A0]+/g, " ");
    cleaned = cleaned.replace(/\(?\s*\b\d{1,3}\s*\/\s*\d{1,3}\b\s*\)?/g, ""); // progresso "3/10", não anos "2026/2027"
    cleaned = cleaned.replace(/\(?\s*\b\d+%\s*\)?/g, "");
    cleaned = cleaned.replace(/\(?\s*\b\d+\s*(?:aulas?|v[ií]deos?|conte[uú]dos?|conclu[ií]das?)\s*\)?/gi, "");
    cleaned = cleaned.replace(/(?:conclu[ií]do|complet[oa]|em\s*andamento|n[aã]o\s*iniciado)\s*$/gi, "");
    cleaned = cleaned.replace(/\(\s*\)/g, "");
    cleaned = cleaned.replace(/[<>:"/\\|?*\x00-\x1F]/g, "");
    cleaned = cleaned.replace(/\s+/g, " ").trim();
    cleaned = cleaned.replace(/^[-–—:]+/, "").replace(/[-–—:]+$/, "").trim();
    return cleaned || `Módulo ${String(fallbackIndex).padStart(2, '0')}`;
  }

  function findModuleNameForLink(link, fallbackIndex = 1) {
    try {
      // Layout atual da Hotmart: <button aria-expanded>"3 O alicerce... 17%"</button><section>...aulas...</section>
      for (let c = link.parentElement, d = 0; d < 10 && c; d++, c = c.parentElement) {
        const sib = c.previousElementSibling;
        const header = sib && (sib.matches("button[aria-expanded]") ? sib : sib.querySelector(":scope > button[aria-expanded]"));
        if (header && !header.contains(link)) {
          const raw = (header.innerText || "").trim().replace(/^\d+\s+/, ""); // tira o número de ordem que a Hotmart põe na frente
          if (raw) return cleanModuleName(raw, fallbackIndex);
        }
      }

      let current = link.parentElement;
      for (let depth = 0; depth < 10 && current; depth++) {
        const headerEl = current.querySelector(
          "button[aria-expanded], [role='button'][class*='module'], [data-testid*='module-header'], [data-testid*='module-title'], [class*='module-header'], [class*='module-title'], [class*='module_title'], [class*='accordion-header'], [class*='group-header'], h2, h3, h4, h5, summary"
        );

        if (headerEl && headerEl !== link && !headerEl.contains(link)) {
          const titleInside = headerEl.querySelector("[class*='title'], [class*='name'], [class*='text'], h2, h3, h4, h5, span, p") || headerEl;
          const rawText = (titleInside.innerText || headerEl.innerText || "").trim();
          const clean = cleanModuleName(rawText, fallbackIndex);
          if (clean && clean.length > 2 && !clean.toLowerCase().startsWith("voltar") && !clean.toLowerCase().startsWith("aula")) {
            return clean;
          }
        }

        const prevSibling = current.previousElementSibling;
        if (prevSibling) {
          const sibHeader = prevSibling.matches("button, [class*='header'], [class*='title'], h2, h3, h4, h5, [data-testid*='module']") 
            ? prevSibling 
            : prevSibling.querySelector("button, [class*='header'], [class*='title'], h2, h3, h4, h5");
          if (sibHeader && sibHeader !== link && !sibHeader.contains(link)) {
            const rawText = (sibHeader.innerText || "").trim();
            const clean = cleanModuleName(rawText, fallbackIndex);
            if (clean && clean.length > 2 && !clean.toLowerCase().startsWith("voltar") && !clean.toLowerCase().startsWith("aula")) {
              return clean;
            }
          }
        }

        current = current.parentElement;
      }
    } catch (e) {}
    return `Módulo ${String(fallbackIndex).padStart(2, '0')}`;
  }

  function normalizeModulesList(rawModules) {
    if (!Array.isArray(rawModules)) return [];

    const ignored = ["voltar", "back", "início", "inicio", "home", "sobre", "comunidade", "compras"];

    return rawModules
      .filter(m => {
        const name = (m.name || m.title || "").toLowerCase().trim();
        return name && !ignored.includes(name) && !name.startsWith("voltar");
      })
      .map((m, mIdx) => {
        const modName = cleanModuleName(m.name || m.title, mIdx + 1);
        const rawPages = m.pages || m.lessons || m.contents || [];

        const cleanPages = (Array.isArray(rawPages) ? rawPages : [])
          .filter(p => {
            const pTitle = (p.name || p.title || "").toLowerCase().trim();
            return !ignored.includes(pTitle) && !pTitle.startsWith("voltar");
          })
          .map((p, pIdx) => {
            const title = sanitizeTitle(p.name || p.title || `Aula ${pIdx + 1}`);
            const hash = p.hash || p.id || p.pageHash || "";
            let pageUrl = p.url || "";
            if (!pageUrl && hash) {
              // Usa a URL atual como molde: ela já tem idioma e ID do produto (/pt-br/club/x/products/123/content/HASH)
              const here = window.location.origin + window.location.pathname;
              const sub = extractSubdomainFromUrl();
              pageUrl = /\/content\/[^/]+/.test(here)
                ? here.replace(/\/content\/[^/]+.*$/, `/content/${hash}`)
                : `${window.location.origin}/club/${sub}/products/content/${hash}`;
            }
            return {
              order: p.pageOrder || p.order || pIdx + 1,
              title: title,
              hash: hash,
              mediaCode: p.mediaCode || (p.mediasSrc && p.mediasSrc[0]?.mediaCode) || "",
              url: pageUrl,
              m3u8Url: p.m3u8Url || "",
              description: p.content || p.description || "",
              attachments: p.attachments || []
            };
          });

        return {
          order: m.moduleOrder || m.order || mIdx + 1,
          name: modName,
          lessons: cleanPages
        };
      })
      .filter(m => m.lessons.length > 0);
  }

  // 1. Escuta dados interceptados pelo inject.js
  window.addEventListener("beforeunload", () => {
    if (isAutoCollecting) console.warn("[Robo] a página está saindo no meio da coleta:", window.location.href, document.activeElement?.href || "");
  });

  window.addEventListener("message", (event) => {
    if (!event.data) return;

    if (event.data.type === "HOTMART_INTERCEPTED_NAVIGATION") {
      const rawData = event.data.data;
      const rawModules = rawData.modules || rawData;
      const normalized = normalizeModulesList(rawModules);

      if (normalized.length > 0) {
        chrome.storage.local.get(["courseStructure"], (res) => {
          const prev = res.courseStructure;
          const structure = {
            courseName: extractCourseName(),
            subdomain: extractSubdomainFromUrl(),
            modules: normalized
          };

          // Preserva m3u8Urls, descrições e anexos anteriores
          if (prev && prev.modules) {
            const dataMap = new Map();
            const modIgnoredMap = new Map();
            prev.modules.forEach(m => {
              if (m.ignored !== undefined) modIgnoredMap.set(m.name, m.ignored);
              (m.lessons || []).forEach(l => {
                dataMap.set(l.hash || l.title, { m3u8Url: l.m3u8Url, description: l.description, attachments: l.attachments });
              });
            });

            structure.modules.forEach(m => {
              if (modIgnoredMap.has(m.name)) {
                m.ignored = modIgnoredMap.get(m.name);
              }
              (m.lessons || []).forEach(l => {
                const saved = dataMap.get(l.hash || l.title);
                if (saved) {
                  if (!l.m3u8Url && saved.m3u8Url) l.m3u8Url = saved.m3u8Url;
                  if (!l.description && saved.description) l.description = saved.description;
                  if (!l.attachments && saved.attachments) l.attachments = saved.attachments;
                }
              });
            });
          }

          chrome.storage.local.set({ courseStructure: structure });
        });
      }
    }

    if (event.data.type === "HOTMART_INTERCEPTED_LESSON_CONTENT") {
      const { hash, content, attachments } = event.data;
      chrome.storage.local.get(["courseStructure"], (res) => {
        if (res.courseStructure && res.courseStructure.modules) {
          let found = false;
          for (const mod of res.courseStructure.modules) {
            for (const l of mod.lessons || []) {
              if (hash && (l.hash === hash || l.url?.includes(hash))) {
                if (content) l.description = content;
                if (attachments && attachments.length > 0) {
                  // Mescla anexos sem perder URLs já resolvidas
                  if (!Array.isArray(l.attachments) || l.attachments.length === 0) {
                    l.attachments = attachments;
                  } else {
                    attachments.forEach(newAtt => {
                      const existing = l.attachments.find(a => a.fileMembershipId === newAtt.fileMembershipId || a.fileName === newAtt.fileName);
                      if (existing) {
                        if (!existing.url && newAtt.url) existing.url = newAtt.url;
                      } else {
                        l.attachments.push(newAtt);
                      }
                    });
                  }
                }
                found = true;
              }
            }
          }
          if (found) {
            chrome.storage.local.set({ courseStructure: res.courseStructure });
          }
        }
      });
    }

    if (event.data.type === "HOTMART_ATTACHMENT_DIRECT_URL") {
      const { url, fileName } = event.data;
      if (url) {
        chrome.storage.local.get(["courseStructure", "activeLessonHash"], (res) => {
          if (res.courseStructure && res.courseStructure.modules) {
            let found = false;
            for (const mod of res.courseStructure.modules) {
              for (const l of mod.lessons || []) {
                const isActive = res.activeLessonHash && (l.hash === res.activeLessonHash || l.url?.includes(res.activeLessonHash));
                if (isActive) {
                  if (!Array.isArray(l.attachments)) l.attachments = [];
                  const emptyAtt = l.attachments.find(a => !a.url || a.url === "");
                  if (emptyAtt) {
                    emptyAtt.url = url;
                    if (fileName && fileName !== "material.pdf" && (!emptyAtt.fileName || emptyAtt.fileName === "material.pdf")) {
                      emptyAtt.fileName = fileName;
                    }
                    found = true;
                  } else if (!l.attachments.some(a => a.url === url)) {
                    l.attachments.push({
                      fileName: fileName || "material.pdf",
                      url: url
                    });
                    found = true;
                  }
                }
              }
            }
            if (found) {
              chrome.storage.local.set({ courseStructure: res.courseStructure });
            }
          }
        });
      }
    }
  });

  // 2. Escaneia a barra lateral e o DOM com auto-expansão segura
  // A Hotmart tem dois <aside>: o menu do clube (sem aulas) e a lista de aulas. Pega o que tem links de aula.
  function lessonPanel() {
    const a = document.querySelector("aside a[href*='/content/'], nav a[href*='/content/'], [class*='sidebar'] a[href*='/content/']");
    return (a && a.closest("aside, nav, [class*='sidebar']")) ||
      document.querySelector("aside, nav, [class*='sidebar'], [class*='navigation'], [class*='curriculum'], [role='navigation']");
  }

  function expandModules() {
    try {
      const sidebar = lessonPanel() || document.body;
      const candidates = sidebar.querySelectorAll(
        "button[aria-expanded='false'], [data-testid*='module'] [aria-expanded='false'], [class*='module'] button, [class*='accordion'] button"
      );

      candidates.forEach((btn) => {
        try {
          const text = (btn.innerText || btn.getAttribute("aria-label") || btn.title || "").toLowerCase();
          const id = (btn.id || "").toLowerCase();
          const className = (btn.className || "").toString().toLowerCase();

          if (
            text.includes("ajuda") || text.includes("help") || text.includes("chat") || 
            text.includes("suporte") ||
            id.includes("chat") || id.includes("help") || id.includes("launcher") ||
            className.includes("chat") || className.includes("help") || className.includes("launcher") ||
            btn.closest("#launcher, [id*='help'], [id*='chat'], [class*='help'], [class*='chat'], [class*='support'], [class*='assistant']")
          ) {
            return;
          }

          if (btn.getAttribute("aria-expanded") === "false" || className.includes("closed") || className.includes("collapsed")) {
            btn.click();
          }
        } catch (e) {}
      });
    } catch (e) {}
  }

  async function scanAndExpandAllModules() {
    expandModules();
    await new Promise(r => setTimeout(r, 2000)); // módulos abertos levam ~2s para renderizar as aulas

    // Busca apenas links DENTRO da barra lateral ou área de navegação de aulas
    const sidebarEl = lessonPanel();
    const rawLinks = sidebarEl ? Array.from(sidebarEl.querySelectorAll("a[href*='/content/']")) : Array.from(document.querySelectorAll("a[href*='/content/']"));

    const ignoredTitles = [
      "voltar", "back", "início", "inicio", "home", "sobre", "comunidade", 
      "painel", "dashboard", "compras", "minhas compras", "certificados", 
      "avaliação", "suporte", "ajuda", "anterior", "próximo", "menu",
      "voltar ao curso", "voltar para o curso", "voltar aos módulos"
    ];

    const currentUrl = window.location.href;
    const activePageDesc = extractCurrentPageDescription();
    const activePageAtts = extractCurrentPageAttachments();
    const modulesMap = new Map();

    if (rawLinks.length > 0) {
      rawLinks.forEach((link) => {
        if (link.closest("[class*='player'], header, [class*='header'], [class*='breadcrumb'], [class*='controls']")) {
          return;
        }

        const href = link.getAttribute("href") || "";
        const hashMatch = href.match(/\/content\/([a-zA-Z0-9_-]{4,})/);
        if (!hashMatch) return;

        const hash = hashMatch[1];
        const isCurrent = currentUrl.includes(hash);
        let titleText = extractCleanTitleFromLink(link, isCurrent);

        if (!titleText || titleText.length < 2) {
          return;
        }

        const lowerTitle = titleText.toLowerCase().trim();
        if (ignoredTitles.includes(lowerTitle) || lowerTitle.startsWith("voltar") || lowerTitle.startsWith("back")) {
          return;
        }

        const modName = findModuleNameForLink(link, modulesMap.size + 1);

        if (!modulesMap.has(modName)) {
          modulesMap.set(modName, []);
        }

        const existing = modulesMap.get(modName);
        if (!existing.some((item) => item.hash === hash || item.title === titleText)) {
          existing.push({
            order: existing.length + 1,
            title: titleText,
            hash: hash,
            url: href.startsWith("http") ? href : `${window.location.origin}${href}`,
            m3u8Url: "",
            description: isCurrent ? activePageDesc : "",
            attachments: isCurrent ? activePageAtts : []
          });
        }
      });
    }

    const compiledModules = [];
    let modIndex = 1;
    for (const [mName, lessons] of modulesMap.entries()) {
      if (lessons.length > 0) {
        compiledModules.push({
          order: modIndex++,
          name: mName,
          lessons: lessons
        });
      }
    }

    const structure = {
      courseName: extractCourseName(),
      subdomain: extractSubdomainFromUrl(),
      modules: compiledModules
    };

    if (compiledModules.length > 0) {
      chrome.storage.local.get(["courseStructure"], (res) => {
        const prev = res.courseStructure;
        if (prev && prev.modules) {
          const dataMap = new Map();
          const modIgnoredMap = new Map();
          prev.modules.forEach(m => {
            if (m.ignored !== undefined) modIgnoredMap.set(m.name, m.ignored);
            (m.lessons || []).forEach(l => {
              dataMap.set(l.hash || l.title, { m3u8Url: l.m3u8Url, description: l.description, attachments: l.attachments });
            });
          });

          structure.modules.forEach(m => {
            if (modIgnoredMap.has(m.name)) {
              m.ignored = modIgnoredMap.get(m.name);
            }
            (m.lessons || []).forEach(l => {
              const saved = dataMap.get(l.hash || l.title);
              if (saved) {
                if (!l.m3u8Url && saved.m3u8Url) l.m3u8Url = saved.m3u8Url;
                if (!l.description && saved.description) l.description = saved.description;
                if (!l.attachments && saved.attachments) l.attachments = saved.attachments;
              }
            });
          });
        }
        chrome.storage.local.set({ courseStructure: structure });
      });
    }

    return structure;
  }

  // 3. Auto-Piloto: Navega pelas aulas automaticamente para pegar os streams .m3u8 e descrições
  async function runAutoCollectStreams(onProgress) {
    if (isAutoCollecting) return;
    isAutoCollecting = true;
    window.postMessage({ type: "SET_AUTO_COLLECTING_MODE", value: true }, "*");

    try {
      await scanAndExpandAllModules();
      await new Promise(r => setTimeout(r, 600));

      const { courseStructure } = await chrome.storage.local.get("courseStructure");
      if (!courseStructure || !courseStructure.modules) {
        isAutoCollecting = false;
        window.postMessage({ type: "SET_AUTO_COLLECTING_MODE", value: false }, "*");
        return { success: false, reason: "Nenhum módulo encontrado" };
      }

      // Filtra aulas apenas dos módulos ativos (não ignorados)
      const allLessons = [];
      courseStructure.modules.forEach(m => {
        if (m.ignored) return; // Pula módulo ignorado!
        (m.lessons || []).forEach(l => allLessons.push(l));
      });

      const total = allLessons.length;
      let collected = 0;

      // 1. CAPTURA IMEDIATA DA AULA ATUALMENTE ABERTA NA TELA
      const currentHashMatch = window.location.href.match(/\/content\/([a-zA-Z0-9_-]{4,})/);
      const currentActiveHash = currentHashMatch ? currentHashMatch[1] : null;

      if (currentActiveHash) {
        await chrome.runtime.sendMessage({ type: "SET_ACTIVE_LESSON", hash: currentActiveHash });

        const allTabs = Array.from(document.querySelectorAll("button, [role='tab'], a"));
        const matTab = allTabs.find(el => {
          const txt = (el.innerText || "").toLowerCase().trim();
          return (txt.startsWith("materiais") || txt.startsWith("material") || txt.startsWith("anexos")) && !el.closest("aside, nav, header") && !leavesPage(el);
        });
        if (matTab && matTab.getAttribute("aria-selected") !== "true") {
          try { matTab.click(); } catch (e) {}
          await new Promise(r => setTimeout(r, 400));
        }

        // Dispara cliques nos botões de Download (o hook intercepta o link e impede salvar em Downloads)
        const dlButtons = Array.from(document.querySelectorAll("button, a, [role='button']")).filter(el => {
          const txt = (el.innerText || "").toLowerCase().trim();
          return (txt === "download" || txt === "baixar" || (txt.includes("download") && !txt.includes("curso"))) && !el.closest("aside, nav, header") && !leavesPage(el);
        });
        dlButtons.forEach(btn => {
          try { btn.click(); } catch (e) {}
        });

        // Tenta detectar e acordar o player de vídeo na tela
        const videoEl = document.querySelector("video");
        let directVideoSrc = "";
        if (videoEl) {
          directVideoSrc = videoEl.src || videoEl.currentSrc || "";
          if (!directVideoSrc || !directVideoSrc.includes(".m3u8")) {
            const srcEl = videoEl.querySelector("source");
            if (srcEl && srcEl.src && srcEl.src.includes(".m3u8")) directVideoSrc = srcEl.src;
          }
          // Se o player estiver pausado/não carregado, dispara um play/pause rápido para a Hotmart emitir o .m3u8
          try {
            videoEl.play().then(() => {
              setTimeout(() => { try { videoEl.pause(); } catch (e) {} }, 300);
            }).catch(() => {});
          } catch (e) {}
        }

        const activeTitle = extractActivePageLessonTitle();
        const activeDesc = extractCurrentPageDescription();
        const activeAtts = extractCurrentPageAttachments();
        const stored = await chrome.storage.local.get(["m3u8Url", "courseStructure"]);

        if (stored.courseStructure && stored.courseStructure.modules) {
          for (const mod of stored.courseStructure.modules) {
            for (const l of mod.lessons || []) {
              if (l.hash === currentActiveHash || l.url?.includes(currentActiveHash)) {
                if (activeTitle && activeTitle.length > 2 && !l.title) l.title = activeTitle;
                if (activeDesc) l.description = activeDesc;
                if (activeAtts && activeAtts.length > 0) l.attachments = activeAtts;
                if (!l.m3u8Url) {
                  if (directVideoSrc && directVideoSrc.includes(".m3u8")) {
                    l.m3u8Url = directVideoSrc;
                  } else if (stored.m3u8Url) {
                    l.m3u8Url = stored.m3u8Url;
                  }
                }
              }
            }
          }
          await chrome.storage.local.set({ courseStructure: stored.courseStructure });
        }
      }

      for (let i = 0; i < allLessons.length; i++) {
        const lesson = allLessons[i];
        const isCurrentActivePage = currentActiveHash && (lesson.hash === currentActiveHash || lesson.url?.includes(currentActiveHash));

        const hasContent = (lesson.m3u8Url || lesson.noVideo) && lesson.description;
        if (hasContent && !isCurrentActivePage) {
          collected++;
          if (onProgress) onProgress({ current: i + 1, total, title: lesson.title, status: "already_collected" });
          continue;
        }

        if (onProgress) onProgress({ current: i + 1, total, title: lesson.title, status: "collecting" });

        await chrome.runtime.sendMessage({ type: "SET_ACTIVE_LESSON", hash: lesson.hash });

        // Se NÃO for a aula atual, clica no menu lateral para navegar
        console.log(`[Robo] ${i + 1}/${total} "${lesson.title}" hash=${lesson.hash}`);
        if (!isCurrentActivePage) {
          const findLink = () => document.querySelector(
            `aside a[href*='${lesson.hash}'], nav a[href*='${lesson.hash}'], [class*='sidebar'] a[href*='${lesson.hash}'], a[href*='/content/${lesson.hash}']`
          );
          let linkEl = findLink();
          if (!linkEl) {
            // Módulo fechado: a aula não está no DOM. Abre os módulos em vez de recarregar a página (recarregar mata o robô)
            expandModules();
            await new Promise(r => setTimeout(r, 2000));
            linkEl = findLink();
          }
          if (linkEl) {
            console.log("[Robo] clicando no menu:", linkEl.href);
            linkEl.click();
          } else if (lesson.url && window.location.href !== lesson.url) {
            console.log("[Robo] link não achado no menu, recarregando página em:", lesson.url);
            window.location.href = lesson.url;
          }
        }

        for (let wait = 0; wait < 10; wait++) {
          await new Promise(r => setTimeout(r, 600));
          const hasPlayer = !!document.querySelector("main video, main iframe[src*='play.hotmart']");

          // Clica na aba Materiais se existir para renderizar na tela
          const allTabs = Array.from(document.querySelectorAll("button, [role='tab'], a"));
          const matTab = allTabs.find(el => {
            const txt = (el.innerText || "").toLowerCase().trim();
            return (txt.startsWith("materiais") || txt.startsWith("material") || txt.startsWith("anexos")) && !el.closest("aside, nav, header") && !leavesPage(el);
          });
          if (matTab && matTab.getAttribute("aria-selected") !== "true") {
            try { matTab.click(); } catch (e) {}
            await new Promise(r => setTimeout(r, 300));
          }

          // Dispara clique no botão Download para gerar a URL assinada da CDN
          const dlButtons = Array.from(document.querySelectorAll("button, a, [role='button']")).filter(el => {
            const txt = (el.innerText || "").toLowerCase().trim();
            return (txt === "download" || txt === "baixar" || (txt.includes("download") && !txt.includes("curso"))) && !el.closest("aside, nav, header") && !leavesPage(el);
          });
          dlButtons.forEach(btn => {
            console.log("[Robo] clicando em download:", btn.tagName, (btn.innerText || "").trim().slice(0, 40), btn.closest("a")?.href || "");
            try { btn.click(); } catch (e) {}
          });

          const realTitle = extractActivePageLessonTitle();
          if (realTitle && realTitle.length > 2 && (!lesson.title || /^Aula \d+$/.test(lesson.title))) {
            lesson.title = realTitle;
          }

          const desc = extractCurrentPageDescription();
          if (desc && (!lesson.description || desc.length > lesson.description.length)) {
            lesson.description = desc;
          }

          const atts = extractCurrentPageAttachments();
          if (atts && atts.length > 0) {
            lesson.attachments = atts;
          }

          const updated = await chrome.storage.local.get("courseStructure");
          let found = false;
          if (updated.courseStructure && updated.courseStructure.modules) {
            for (const mod of updated.courseStructure.modules) {
              for (const l of mod.lessons || []) {
                if (l.hash === lesson.hash) {
                  if (l.m3u8Url) lesson.m3u8Url = l.m3u8Url;
                  if (l.description) lesson.description = l.description;
                  if (l.attachments && l.attachments.length > 0) lesson.attachments = l.attachments;

                  l.title = lesson.title || l.title;
                  l.description = lesson.description || l.description || "";
                  l.attachments = lesson.attachments || l.attachments || [];

                  // Aula com player só conta quando o vídeo chegou; anexo sozinho só vale para aula sem player
                  if (l.m3u8Url) {
                    found = true;
                  } else if (!hasPlayer && l.attachments && l.attachments.length > 0) {
                    found = true;
                    lesson.noVideo = true;
                  }
                  break;
                }
              }
              if (found) break;
            }
          }
          if (found) {
            collected++;
            break;
          }
        }
      }

      await chrome.storage.local.set({ courseStructure });

      isAutoCollecting = false;
      window.postMessage({ type: "SET_AUTO_COLLECTING_MODE", value: false }, "*");
      return { success: true, total, collected };
    } catch (e) {
      console.error("[Robo] parou com erro:", e);
      isAutoCollecting = false;
      window.postMessage({ type: "SET_AUTO_COLLECTING_MODE", value: false }, "*");
      return { success: false, error: String(e) };
    }
  }

  // Responde a mensagens do popup
  chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
    if (request.type === "SCAN_CURRICULUM_NOW") {
      scanAndExpandAllModules().then((result) => sendResponse({
        success: true,
        modulesCount: result.modules.length,
        lessonsCount: result.modules.reduce((acc, m) => acc + m.lessons.length, 0),
        structure: result
      }));
      return true;
    }

    if (request.type === "START_AUTO_COLLECT") {
      runAutoCollectStreams((progress) => {
        chrome.runtime.sendMessage({ type: "COLLECT_PROGRESS", progress }).catch(() => {});
      }).then((res) => {
        sendResponse(res);
      });
      return true;
    }
  });

  setTimeout(scanAndExpandAllModules, 1500);
})();
