// Popup script for Hotmart Token & Video Grabber

document.addEventListener("DOMContentLoaded", async () => {
  const captureToggle = document.getElementById("captureToggle");
  const switchCard = document.querySelector(".switch-card");
  const switchDesc = document.getElementById("switchDesc");
  const m3u8Input = document.getElementById("m3u8Input");
  const lessonTitleInput = document.getElementById("lessonTitleInput");
  const copyM3u8Btn = document.getElementById("copyM3u8Btn");
  const copyFfmpegBtn = document.getElementById("copyFfmpegBtn");
  const videoStatusBadge = document.getElementById("videoStatusBadge");
  const tokenInput = document.getElementById("tokenInput");
  const statusBadge = document.getElementById("statusBadge");
  const statusText = document.getElementById("statusText");
  const scanCurriculumBtn = document.getElementById("scanCurriculumBtn");
  const autoCollectBtn = document.getElementById("autoCollectBtn");
  const autoProgressContainer = document.getElementById("autoProgressContainer");
  const progressText = document.getElementById("progressText");
  const progressPercent = document.getElementById("progressPercent");
  const progressFill = document.getElementById("progressFill");
  const curriculumPreview = document.getElementById("curriculumPreview");
  const courseStatsBadge = document.getElementById("courseStatsBadge");
  const selectAllModulesBtn = document.getElementById("selectAllModulesBtn");
  const unselectAllModulesBtn = document.getElementById("unselectAllModulesBtn");
  const downloadCourseJsonBtn = document.getElementById("downloadCourseJsonBtn");
  const clearBtn = document.getElementById("clearBtn");
  const toast = document.getElementById("toast");

  function showToast(msg) {
    toast.textContent = msg;
    toast.classList.remove("hidden");
    setTimeout(() => {
      toast.classList.add("hidden");
    }, 2800);
  }

  function sanitizeFileName(name) {
    if (!name) return "aula";
    let cleaned = name
      // 1. Normaliza quebras de linha e espaços
      .replace(/[\r\n\t\u00A0]+/g, " ")
      // 2. Remove durações com dois pontos (ex: "17:51 Aula", "03:27 - Nome", "(17:51)")
      .replace(/\(?\b\d{1,2}:\d{2}(?::\d{2})?\b\)?/gi, "")
      // 3. Remove durações coladas em letras (ex: "1751Ferramentas", "0327Operação", "0133Certificado")
      .replace(/^\s*\d{3,4}\s*/, "")
      // 4. Remove sufixos de duração (ex: "15 min", "15m", "15minutos")
      .replace(/\b\d{1,3}\s*(min|mins|minutos|seg|s|h|horas)\b/gi, "")
      // 5. Remove status do player mesmo colado no texto
      .replace(/(?:tocando\s*agora|reproduzindo\s*agora|playing\s*now|assistindo\s*agora|aula\s*atual|em\s*reprodu[çc][aã]o)\s*/gi, "")
      .replace(/(?:conclu[ií]do|assistido|completo|visto|n[aã]o\s*iniciado)\s*/gi, "")
      // 6. Remove símbolos de play/check/status
      .replace(/^[▶►⏸✓✔•\s|–-]+/, "")
      .replace(/[▶►⏸✓✔•\s|–-]+$/, "")
      // 7. Remove caracteres proibidos no sistema de arquivos
      .replace(/[<>:"/\\|?*\x00-\x1F]/g, "")
      .replace(/\s+/g, " ")
      .trim();

    cleaned = cleaned.replace(/^[-–—:]+/, "").replace(/[-–—:]+$/, "").trim();
    return cleaned || "aula";
  }

  function renderCurriculum(structure) {
    if (!structure || !structure.modules || structure.modules.length === 0) {
      curriculumPreview.innerHTML = `
        <p class="text-muted" style="font-size: 11px; padding: 6px; text-align: center;">
          Nenhum módulo catalogado. Clique em "1. Escanear Grade" acima.
        </p>`;
      courseStatsBadge.textContent = "0 aulas";
      return;
    }

    let totalLessons = 0;
    let totalWithVideo = 0;
    let activeLessons = 0;
    let ignoredLessons = 0;
    let html = "";

    structure.modules.forEach((mod, mIdx) => {
      const lessons = mod.lessons || [];
      const isIgnored = !!mod.ignored;
      totalLessons += lessons.length;
      if (isIgnored) {
        ignoredLessons += lessons.length;
      } else {
        activeLessons += lessons.length;
      }

      html += `
        <div class="curriculum-mod ${isIgnored ? 'is-ignored' : ''}">
          <label class="curriculum-mod-left" title="Desmarque para ignorar este módulo">
            <input type="checkbox" class="mod-checkbox" data-mod-idx="${mIdx}" ${!isIgnored ? 'checked' : ''} />
            <span>📁 ${mod.name} (${lessons.length})</span>
          </label>
          ${isIgnored ? '<span class="badge-ignored">IGNORADO</span>' : ''}
        </div>`;

      lessons.forEach((l, lIdx) => {
        const cleanTitle = sanitizeFileName(l.title || `Aula ${lIdx + 1}`);
        const hasVideo = !!l.m3u8Url;
        const matCount = (l.attachments || []).length;
        if ((hasVideo || matCount > 0) && !isIgnored) totalWithVideo++;

        let badgeHtml = "";
        if (hasVideo) {
          badgeHtml += `<span class="badge-ok" title="Vídeo capturado">✓ Vídeo</span>`;
        }
        if (matCount > 0) {
          badgeHtml += ` <span class="badge-ok" style="background: #8b5cf6;" title="${matCount} material(is) capturado(s)">📎 ${matCount} mat</span>`;
        }
        if (!hasVideo && matCount === 0) {
          badgeHtml = `<span class="badge-pending" title="Aguardando coleta">Pendente</span>`;
        }

        const icon = hasVideo ? "🎬" : (matCount > 0 ? "📎" : "📄");

        html += `
          <div class="curriculum-item-row ${isIgnored ? 'is-ignored' : ''}">
            <span class="curriculum-item-title" title="${cleanTitle}">${icon} ${cleanTitle}</span>
            <div style="display: flex; gap: 4px; align-items: center;">${badgeHtml}</div>
          </div>`;
      });
    });

    const ignoredStr = ignoredLessons > 0 ? ` (${ignoredLessons} ignoradas)` : "";
    courseStatsBadge.textContent = `${totalWithVideo}/${activeLessons} vídeos${ignoredStr}`;
    curriculumPreview.innerHTML = html;

    // Escuta cliques nos checkboxes de cada módulo
    curriculumPreview.querySelectorAll(".mod-checkbox").forEach((chk) => {
      chk.addEventListener("change", (e) => {
        const idx = parseInt(e.target.getAttribute("data-mod-idx"), 10);
        if (structure.modules[idx]) {
          structure.modules[idx].ignored = !e.target.checked;
          chrome.storage.local.set({ courseStructure: structure }, () => {
            renderCurriculum(structure);
          });
        }
      });
    });
  }

  function updateUI(data) {
    const isCapturing = !!data.isCapturing;
    const token = data.token || "";
    const m3u8Url = data.m3u8Url || "";
    const lessonTitle = data.lessonTitle || "";

    captureToggle.checked = isCapturing;
    if (switchCard) {
      if (isCapturing) {
        switchCard.classList.add("active");
        if (switchDesc) switchDesc.textContent = "Capturando vídeos e requisições...";
      } else {
        switchCard.classList.remove("active");
        if (switchDesc) switchDesc.textContent = "Pausado (clique para ativar)";
      }
    }

    m3u8Input.value = m3u8Url;
    if (lessonTitle) {
      lessonTitleInput.value = lessonTitle;
    }

    if (m3u8Url) {
      videoStatusBadge.textContent = "Vídeo Pronto";
      videoStatusBadge.className = "badge-mini badge-success";
    } else {
      videoStatusBadge.textContent = isCapturing ? "Aguardando play..." : "Pausado";
      videoStatusBadge.className = "badge-mini";
    }

    tokenInput.value = token;

    if (m3u8Url) {
      statusBadge.className = "badge badge-success";
      statusText.textContent = "Vídeo Pronto";
    } else if (token) {
      statusBadge.className = "badge badge-success";
      statusText.textContent = "Conectado";
    } else if (isCapturing) {
      statusBadge.className = "badge badge-success";
      statusText.textContent = "Ativo";
    } else {
      statusBadge.className = "badge badge-disabled";
      statusText.textContent = "Desativado";
    }

    renderCurriculum(data.courseStructure);
  }

  // Carrega dados salvos
  chrome.storage.local.get(["isCapturing", "token", "subdomain", "m3u8Url", "lessonTitle", "courseStructure"], (result) => {
    updateUI(result);
  });

  // Atualiza em tempo real se o storage mudar
  chrome.storage.onChanged.addListener((changes, area) => {
    if (area === "local") {
      chrome.storage.local.get(["isCapturing", "token", "subdomain", "m3u8Url", "lessonTitle", "courseStructure"], (res) => {
        updateUI(res);
      });
    }
  });

  // Toggle captura
  captureToggle.addEventListener("change", (e) => {
    const isCapturing = e.target.checked;
    chrome.runtime.sendMessage({ type: "SET_CAPTURING", isCapturing }, () => {
      chrome.storage.local.get(["isCapturing", "token", "subdomain", "m3u8Url", "lessonTitle", "courseStructure"], (result) => {
        updateUI(result);
        if (isCapturing) {
          showToast("🟢 Captura ATIVADA! Dê play na aula.");
        } else {
          showToast("⚪ Captura DESATIVADA.");
        }
      });
    });
  });

  // 1. Botão Escanear Grade
  scanCurriculumBtn.addEventListener("click", async () => {
    try {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      if (!tab || !tab.id) {
        showToast("Abra a página do curso no navegador primeiro!");
        return;
      }

      showToast("🔍 Escaneando e expandindo todos os módulos...");
      chrome.tabs.sendMessage(tab.id, { type: "SCAN_CURRICULUM_NOW" }, (res) => {
        if (chrome.runtime.lastError) {
          showToast("Recarregue a página da aula e tente novamente.");
          return;
        }
        if (res && res.structure) {
          renderCurriculum(res.structure);
          showToast(`✓ Encontradas ${res.lessonsCount} aulas em ${res.modulesCount} módulos!`);
        }
      });
    } catch (e) {
      showToast("Erro ao escanear a página.");
    }
  });

  // 2. Botão Auto-Piloto de Coleta de Vídeos M3U8
  autoCollectBtn.addEventListener("click", async () => {
    try {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      if (!tab || !tab.id) {
        showToast("Abra a página do curso primeiro!");
        return;
      }

      autoProgressContainer.classList.remove("hidden");
      progressText.textContent = "Iniciando Auto-Piloto de Coleta...";
      progressPercent.textContent = "0%";
      progressFill.style.width = "0%";

      // Garante que a captura está ligada
      chrome.runtime.sendMessage({ type: "SET_CAPTURING", isCapturing: true });

      chrome.tabs.sendMessage(tab.id, { type: "START_AUTO_COLLECT" }, (res) => {
        if (chrome.runtime.lastError) {
          showToast("Recarregue a página da aula para ativar o Auto-Piloto.");
          autoProgressContainer.classList.add("hidden");
          return;
        }
        if (res && res.success) {
          showToast(`🎉 Coleta finalizada: ${res.collected}/${res.total} vídeos prontos!`);
          progressText.textContent = `Concluído: ${res.collected}/${res.total} vídeos`;
          progressPercent.textContent = "100%";
          progressFill.style.width = "100%";
        } else {
          showToast(`Aviso: ${res?.reason || 'Finalizado'}`);
        }
      });
    } catch (e) {
      showToast("Erro ao iniciar Auto-Piloto.");
      autoProgressContainer.classList.add("hidden");
    }
  });

  // Escuta progresso do Auto-Piloto
  chrome.runtime.onMessage.addListener((msg) => {
    if (msg.type === "COLLECT_PROGRESS" && msg.progress) {
      const p = msg.progress;
      autoProgressContainer.classList.remove("hidden");
      const pct = Math.round((p.current / p.total) * 100);
      progressText.textContent = `[${p.current}/${p.total}] ${p.title}`;
      progressPercent.textContent = `${pct}%`;
      progressFill.style.width = `${pct}%`;
    }
  });

  // Monta o curso coletado (com token) e entrega o JSON pronto para salvar ou enviar ao painel
  function montarCurso(feito) {
    chrome.storage.local.get(["courseStructure", "token", "subdomain", "m3u8Url"], (res) => {
      const payload = res.courseStructure || {
        courseName: "Curso Hotmart",
        subdomain: res.subdomain || "novo-mundo-5d",
        modules: []
      };
      payload.token = res.token || "";
      if (!payload.subdomain && res.subdomain) payload.subdomain = res.subdomain;

      // Se não tem módulos mas tem m3u8 avulso
      if (payload.modules.length === 0 && res.m3u8Url) {
        payload.modules.push({
          order: 1,
          name: "Modulo 01",
          lessons: [{
            order: 1,
            title: sanitizeFileName(lessonTitleInput.value || "Aula 01"),
            m3u8Url: res.m3u8Url
          }]
        });
      }

      if (payload.modules.length === 0) {
        showToast("⚠️ Nenhuma aula catalogada. Clique em '1. Escanear Grade' primeiro!");
        return;
      }

      // Filtra apenas os módulos selecionados (não ignorados)
      const activeModules = (payload.modules || []).filter(m => !m.ignored);
      if (activeModules.length === 0) {
        showToast("⚠️ Todos os módulos estão desmarcados. Marque ao menos um módulo!");
        return;
      }
      payload.modules = activeModules;

      // Sanitiza todos os nomes de aulas e módulos no payload final
      payload.courseName = sanitizeFileName(payload.courseName || "Curso");
      payload.modules.forEach((m, mIdx) => {
        m.name = sanitizeFileName(m.name || `Modulo ${mIdx + 1}`);
        (m.lessons || []).forEach((l, lIdx) => {
          l.title = sanitizeFileName(l.title || `Aula ${lIdx + 1}`);
        });
      });

      feito(JSON.stringify(payload, null, 2));
    });
  }

  // 3. Salvar arquivo curso.json para rodar no script Python
  downloadCourseJsonBtn.addEventListener("click", (e) => {
    e.preventDefault();
    montarCurso((jsonStr) => {
      const blob = new Blob([jsonStr], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "curso.json";
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      showToast("💾 Arquivo 'curso.json' salvo com sucesso!");
    });
  });

  // Painel de download (python painel.py)
  const PAINEL = "http://127.0.0.1:8765";
  const PAINEL_DESLIGADO = "⚠️ Painel desligado. Rode uma vez: python painel.py --instalar";

  document.getElementById("sendToPanelBtn").addEventListener("click", (e) => {
    e.preventDefault();
    montarCurso((jsonStr) => {
      fetch(`${PAINEL}/curso`, { method: "POST", headers: { "Content-Type": "application/json" }, body: jsonStr })
        .then((r) => showToast(r.ok ? "📤 Curso enviado ao painel!" : `⚠️ O painel recusou o curso (HTTP ${r.status})`))
        .catch(() => showToast(PAINEL_DESLIGADO));
    });
  });

  document.getElementById("openPanelBtn").addEventListener("click", (e) => {
    e.preventDefault();
    fetch(`${PAINEL}/estado`)
      .then(() => chrome.tabs.create({ url: `${PAINEL}/` }))
      .catch(() => showToast(PAINEL_DESLIGADO));
  });

  // Marcar todos os módulos
  if (selectAllModulesBtn) {
    selectAllModulesBtn.addEventListener("click", () => {
      chrome.storage.local.get(["courseStructure"], (res) => {
        if (res.courseStructure && res.courseStructure.modules && res.courseStructure.modules.length > 0) {
          res.courseStructure.modules.forEach((m) => {
            m.ignored = false;
          });
          chrome.storage.local.set({ courseStructure: res.courseStructure }, () => {
            renderCurriculum(res.courseStructure);
            showToast("✓ Todos os módulos foram marcados!");
          });
        } else {
          showToast("Nenhum módulo escaneado ainda. Clique em '1. Escanear Grade'.");
        }
      });
    });
  }

  // Desmarcar todos os módulos
  if (unselectAllModulesBtn) {
    unselectAllModulesBtn.addEventListener("click", () => {
      chrome.storage.local.get(["courseStructure"], (res) => {
        if (res.courseStructure && res.courseStructure.modules && res.courseStructure.modules.length > 0) {
          res.courseStructure.modules.forEach((m) => {
            m.ignored = true;
          });
          chrome.storage.local.set({ courseStructure: res.courseStructure }, () => {
            renderCurriculum(res.courseStructure);
            showToast("✗ Todos os módulos foram desmarcados!");
          });
        } else {
          showToast("Nenhum módulo escaneado ainda. Clique em '1. Escanear Grade'.");
        }
      });
    });
  }

  // Copiar link .m3u8 avulso
  copyM3u8Btn.addEventListener("click", async () => {
    if (!m3u8Input.value) {
      showToast("Nenhum stream .m3u8 capturado ainda. Dê play no vídeo!");
      return;
    }
    await navigator.clipboard.writeText(m3u8Input.value);
    showToast("✓ Link .m3u8 copiado!");
  });

  // Copiar comando FFMPEG avulso
  copyFfmpegBtn.addEventListener("click", async () => {
    const url = m3u8Input.value;
    if (!url) {
      showToast("Dê play no vídeo para capturar o stream primeiro!");
      return;
    }
    const rawName = lessonTitleInput.value.trim() || "aula";
    const fileName = sanitizeFileName(rawName);
    const cmd = `ffmpeg -hide_banner -y -protocol_whitelist file,http,https,tcp,tls,crypto -headers $'Referer: https://play.hotmart.com/\\r\\nOrigin: https://play.hotmart.com\\r\\n' -i "${url}" -c copy -bsf:a aac_adtstoasc "${fileName}.mp4"`;
    await navigator.clipboard.writeText(cmd);
    showToast(`✓ Comando copiado para "${fileName}.mp4"!`);
  });

  // Toggle visualização token
  let isTokenVisible = false;
  toggleTokenBtn.addEventListener("click", () => {
    isTokenVisible = !isTokenVisible;
    tokenInput.type = isTokenVisible ? "text" : "password";
    toggleTokenBtn.textContent = isTokenVisible ? "🙈 Ocultar" : "👁️ Mostrar";
  });

  // Copiar token
  copyTokenBtn.addEventListener("click", async () => {
    if (!tokenInput.value) return;
    await navigator.clipboard.writeText(tokenInput.value);
    showToast("✓ Token copiado!");
  });

  // Limpar dados
  clearBtn.addEventListener("click", (e) => {
    e.preventDefault();
    if (confirm("Deseja limpar todos os dados salvos nesta extensão?")) {
      chrome.runtime.sendMessage({ type: "CLEAR_DATA" }, () => {
        lessonTitleInput.value = "";
        updateUI({ isCapturing: false });
        showToast("Dados limpos com sucesso.");
      });
    }
  });
});
