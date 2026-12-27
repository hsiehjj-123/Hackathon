(function () {
  "use strict";

  function showToast(message, type) {
    var container = document.getElementById("toastContainer");
    if (!container) return;
    var el = document.createElement("div");
    el.className = "toast align-items-center text-bg-" + (type || "success") + " border-0";
    el.setAttribute("role", "status");
    el.setAttribute("aria-live", "polite");
    var flex = document.createElement("div");
    flex.className = "d-flex";
    var body = document.createElement("div");
    body.className = "toast-body";
    body.textContent = message;
    var close = document.createElement("button");
    close.type = "button";
    close.className = "btn-close btn-close-white me-2 m-auto";
    close.setAttribute("data-bs-dismiss", "toast");
    close.setAttribute("aria-label", "Close");
    flex.appendChild(body);
    flex.appendChild(close);
    el.appendChild(flex);
    container.appendChild(el);
    el.addEventListener("hidden.bs.toast", function () {
      el.remove();
    });
    new bootstrap.Toast(el, { delay: 4000 }).show();
  }

  document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(function (el) {
    new bootstrap.Tooltip(el);
  });

  var MODE_LABELS = {
    qwen: "Qwen AI",
    demo: "Demo heuristic",
    fallback: "Heuristic fallback"
  };

  function scoreMeta(score) {
    if (score >= 7) return { label: "Urgent", bar: "bg-danger", text: "text-danger" };
    if (score >= 4) return { label: "Needs follow-up", bar: "bg-warning", text: "text-warning" };
    return { label: "Low priority", bar: "bg-success", text: "text-success" };
  }

  function makeDetail(label, value) {
    var wrap = document.createElement("div");
    wrap.className = "col-sm-6";
    var labelEl = document.createElement("div");
    labelEl.className = "detail-label";
    labelEl.textContent = label;
    var valueEl = document.createElement("div");
    valueEl.className = "fw-semibold";
    valueEl.textContent = value;
    wrap.appendChild(labelEl);
    wrap.appendChild(valueEl);
    return wrap;
  }

  function renderResult(container, payload) {
    var data = payload.data || {};
    var score = Number(data.urgency_score) || 0;
    var meta = scoreMeta(score);

    container.textContent = "";
    var card = document.createElement("div");
    card.className = "ai-result";

    var header = document.createElement("div");
    header.className = "d-flex justify-content-between align-items-center flex-wrap gap-2 mb-3";
    var title = document.createElement("div");
    title.className = "fw-semibold";
    var titleIcon = document.createElement("i");
    titleIcon.className = "bi bi-stars me-1";
    title.appendChild(titleIcon);
    title.appendChild(document.createTextNode("AI extraction result"));
    var badge = document.createElement("span");
    badge.className = "ai-badge";
    badge.textContent = MODE_LABELS[payload.mode] || "AI";
    header.appendChild(title);
    header.appendChild(badge);

    var grid = document.createElement("div");
    grid.className = "row g-3 mb-3";
    grid.appendChild(makeDetail("Resident", data.resident_name || "Unknown"));
    grid.appendChild(makeDetail("Address", data.address || "Unknown"));
    grid.appendChild(makeDetail("Detected language", data.source_language || "Unknown"));

    var urgencyWrap = document.createElement("div");
    urgencyWrap.className = "mb-3";
    var urgencyTop = document.createElement("div");
    urgencyTop.className = "d-flex justify-content-between small mb-1";
    var urgencyLabel = document.createElement("span");
    urgencyLabel.className = "detail-label";
    urgencyLabel.textContent = "Urgency score";
    var urgencyValue = document.createElement("span");
    urgencyValue.className = "fw-semibold " + meta.text;
    urgencyValue.textContent = score + "/10 · " + meta.label;
    urgencyTop.appendChild(urgencyLabel);
    urgencyTop.appendChild(urgencyValue);

    var progress = document.createElement("div");
    progress.className = "progress";
    var bar = document.createElement("div");
    bar.className = "progress-bar " + meta.bar;
    bar.style.width = Math.max(5, score * 10) + "%";
    bar.setAttribute("role", "progressbar");
    bar.setAttribute("aria-valuenow", String(score));
    bar.setAttribute("aria-valuemin", "1");
    bar.setAttribute("aria-valuemax", "10");
    progress.appendChild(bar);
    urgencyWrap.appendChild(urgencyTop);
    urgencyWrap.appendChild(progress);

    var concernsWrap = document.createElement("div");
    concernsWrap.className = "mb-3";
    var concernsLabel = document.createElement("div");
    concernsLabel.className = "detail-label mb-1";
    concernsLabel.textContent = "Key signals";
    var chips = document.createElement("div");
    chips.className = "d-flex flex-wrap gap-1";
    (data.concerns || []).forEach(function (concern) {
      var chip = document.createElement("span");
      chip.className = "badge signal-badge";
      chip.textContent = concern;
      chips.appendChild(chip);
    });
    concernsWrap.appendChild(concernsLabel);
    concernsWrap.appendChild(chips);

    var translation = null;
    if (data.english_translation) {
      translation = document.createElement("div");
      translation.className = "mb-3";
      var translationLabel = document.createElement("div");
      translationLabel.className = "detail-label mb-1";
      translationLabel.textContent = "English translation";
      var translationText = document.createElement("div");
      translationText.className = "reasoning-box small";
      translationText.textContent = data.english_translation;
      translation.appendChild(translationLabel);
      translation.appendChild(translationText);
    }

    var reasoning = document.createElement("div");
    reasoning.className = "reasoning-box small";
    var reasoningLabel = document.createElement("div");
    reasoningLabel.className = "detail-label mb-1";
    reasoningLabel.textContent = "Why this score";
    var reasoningText = document.createElement("div");
    reasoningText.textContent = data.ai_reasoning || "No reasoning provided.";
    reasoning.appendChild(reasoningLabel);
    reasoning.appendChild(reasoningText);

    card.appendChild(header);
    card.appendChild(grid);
    card.appendChild(urgencyWrap);
    card.appendChild(concernsWrap);
    if (translation) card.appendChild(translation);
    card.appendChild(reasoning);

    if (payload.emergency) {
      var emergencyNote = document.createElement("div");
      emergencyNote.className = "alert alert-danger small mt-3 mb-0";
      emergencyNote.setAttribute("role", "alert");
      var emergencyIcon = document.createElement("i");
      emergencyIcon.className = "bi bi-exclamation-octagon me-1";
      emergencyNote.appendChild(emergencyIcon);
      emergencyNote.appendChild(
        document.createTextNode(
          "Possible emergency: if anyone is in immediate danger, call 995 now."
        )
      );
      card.appendChild(emergencyNote);
    }

    if (payload.mode !== "qwen") {
      var note = document.createElement("div");
      note.className = "alert alert-warning small mt-3 mb-0";
      note.textContent =
        payload.mode === "demo"
          ? "Demo mode: add DASHSCOPE_API_KEY to .env and restart to let Qwen analyse reports."
          : "Qwen could not be reached, so local heuristics were used. Check your key, quota or network.";
      card.appendChild(note);
    }

    container.appendChild(card);
  }

  var recordVoiceBtn = document.getElementById("recordVoiceBtn");
  if (recordVoiceBtn) {
    var stopVoiceBtn = document.getElementById("stopVoiceBtn");
    var voiceTimer = document.getElementById("voiceTimer");
    var voiceHint = document.getElementById("voiceHint");
    var voicePlayback = document.getElementById("voicePlayback");
    var voiceActions = document.getElementById("voiceActions");
    var transcribeVoiceBtn = document.getElementById("transcribeVoiceBtn");
    var transcribeSpinner = document.getElementById("transcribeSpinner");
    var transcribeIcon = document.getElementById("transcribeIcon");
    var transcribeLabel = document.getElementById("transcribeLabel");
    var discardVoiceBtn = document.getElementById("discardVoiceBtn");
    var voiceAlert = document.getElementById("voiceAlert");
    var voiceStatus = document.getElementById("voiceStatus");
    var voiceResult = document.getElementById("voiceResult");
    var voiceTranscript = document.getElementById("voiceTranscript");
    var voiceLanguage = document.getElementById("voiceLanguage");
    var voiceTranslationWrap = document.getElementById("voiceTranslationWrap");
    var voiceTranslation = document.getElementById("voiceTranslation");

    var MAX_VOICE_MS = 120000;
    var voiceRecorder = null;
    var voiceStream = null;
    var voiceChunks = [];
    var voiceBlob = null;
    var voiceTimerId = null;
    var voiceStartedAt = 0;
    var voicePlaybackUrl = null;

    function pickVoiceMime() {
      var candidates = [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/ogg;codecs=opus",
        "audio/ogg",
        "audio/mp4"
      ];
      if (!window.MediaRecorder || !window.MediaRecorder.isTypeSupported) return "";
      for (var i = 0; i < candidates.length; i += 1) {
        if (window.MediaRecorder.isTypeSupported(candidates[i])) return candidates[i];
      }
      return "";
    }

    function setVoiceStatus(text, tone) {
      voiceStatus.textContent = text;
      voiceStatus.className = "badge " + (tone || "text-bg-light border");
    }

    function setVoiceAlert(message) {
      voiceAlert.textContent = message;
      voiceAlert.classList.remove("d-none");
    }

    function clearVoiceAlert() {
      voiceAlert.textContent = "";
      voiceAlert.classList.add("d-none");
    }

    function formatVoiceTime(ms) {
      var total = Math.floor(ms / 1000);
      var minutes = Math.floor(total / 60);
      var seconds = total % 60;
      return minutes + ":" + (seconds < 10 ? "0" : "") + seconds;
    }

    function stopVoiceTracks() {
      if (voiceStream) {
        voiceStream.getTracks().forEach(function (track) { track.stop(); });
        voiceStream = null;
      }
    }

    function releaseVoicePlayback() {
      if (voicePlaybackUrl) {
        URL.revokeObjectURL(voicePlaybackUrl);
        voicePlaybackUrl = null;
      }
      voicePlayback.removeAttribute("src");
      voicePlayback.load();
      voicePlayback.classList.add("d-none");
    }

    function clearVoiceResult() {
      voiceResult.classList.add("d-none");
      voiceTranslationWrap.classList.add("d-none");
      voiceTranscript.textContent = "";
      voiceLanguage.textContent = "Unknown";
      voiceTranslation.textContent = "";
    }

    function discardVoice() {
      if (voiceRecorder && voiceRecorder.state !== "inactive") {
        voiceRecorder.stop();
      }
      stopVoiceTracks();
      clearInterval(voiceTimerId);
      voiceChunks = [];
      voiceBlob = null;
      releaseVoicePlayback();
      voiceActions.classList.add("d-none");
      clearVoiceResult();
      clearVoiceAlert();
      voiceTimer.classList.add("d-none");
      stopVoiceBtn.classList.add("d-none");
      recordVoiceBtn.classList.remove("d-none");
      recordVoiceBtn.innerHTML = '<i class="bi bi-mic-fill me-1"></i>Start recording';
      voiceHint.textContent = "Up to 2 minutes.";
      setVoiceStatus("Optional");
    }

    function stopVoiceRecording() {
      if (voiceRecorder && voiceRecorder.state !== "inactive") {
        voiceRecorder.stop();
      }
    }

    function startVoiceRecording() {
      clearVoiceAlert();
      clearVoiceResult();
      voiceActions.classList.add("d-none");
      voiceBlob = null;
      releaseVoicePlayback();
      stopVoiceBtn.classList.add("d-none");
      recordVoiceBtn.classList.add("d-none");
      voiceTimer.classList.remove("d-none");
      voiceTimer.textContent = "0:00";
      setVoiceStatus("Recording", "text-bg-danger");
      voiceHint.textContent = "Speak clearly. Tap stop when you are done.";

      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder) {
        recordVoiceBtn.classList.remove("d-none");
        voiceTimer.classList.add("d-none");
        setVoiceStatus("Unavailable", "text-bg-warning");
        setVoiceAlert("Voice notes need microphone support. Use Chrome, Edge or Firefox.");
        return;
      }
      var mimeType = pickVoiceMime();
      if (!mimeType) {
        recordVoiceBtn.classList.remove("d-none");
        voiceTimer.classList.add("d-none");
        setVoiceStatus("Unavailable", "text-bg-warning");
        setVoiceAlert("This browser cannot record a supported audio format. Use Chrome, Edge or Firefox.");
        return;
      }

      navigator.mediaDevices.getUserMedia({ audio: true })
        .then(function (stream) {
          voiceStream = stream;
          voiceChunks = [];
          voiceRecorder = new MediaRecorder(stream, { mimeType: mimeType });
          voiceRecorder.ondataavailable = function (event) {
            if (event.data && event.data.size > 0) voiceChunks.push(event.data);
          };
          voiceRecorder.onstop = function () {
            clearInterval(voiceTimerId);
            stopVoiceTracks();
            voiceTimer.classList.add("d-none");
            stopVoiceBtn.classList.add("d-none");
            recordVoiceBtn.classList.remove("d-none");
            recordVoiceBtn.innerHTML = '<i class="bi bi-mic-fill me-1"></i>Record again';
            voiceBlob = new Blob(voiceChunks, {
              type: (voiceRecorder && voiceRecorder.mimeType) || mimeType
            });
            voiceChunks = [];
            if (!voiceBlob.size) {
              setVoiceStatus("Error", "text-bg-danger");
              setVoiceAlert("The recording was empty. Please try again.");
              return;
            }
            voicePlaybackUrl = URL.createObjectURL(voiceBlob);
            voicePlayback.src = voicePlaybackUrl;
            voicePlayback.classList.remove("d-none");
            voiceActions.classList.remove("d-none");
            voiceHint.textContent = "Recording ready. Transcribe it, or record again.";
            setVoiceStatus("Recorded", "text-bg-success");
          };
          voiceRecorder.start();
          stopVoiceBtn.classList.remove("d-none");
          voiceStartedAt = Date.now();
          voiceTimerId = setInterval(function () {
            var elapsed = Date.now() - voiceStartedAt;
            voiceTimer.textContent = formatVoiceTime(elapsed);
            if (elapsed >= MAX_VOICE_MS) stopVoiceRecording();
          }, 250);
        })
        .catch(function (err) {
          recordVoiceBtn.classList.remove("d-none");
          voiceTimer.classList.add("d-none");
          stopVoiceBtn.classList.add("d-none");
          setVoiceStatus("Error", "text-bg-danger");
          if (err && err.name === "NotAllowedError") {
            setVoiceAlert("Microphone permission was denied. Allow access in your browser and try again.");
          } else {
            setVoiceAlert("Could not start recording: " + (err.message || "unknown error"));
          }
        });
    }

    recordVoiceBtn.addEventListener("click", startVoiceRecording);
    stopVoiceBtn.addEventListener("click", stopVoiceRecording);
    discardVoiceBtn.addEventListener("click", discardVoice);

    transcribeVoiceBtn.addEventListener("click", function () {
      if (!voiceBlob) return;
      clearVoiceAlert();
      transcribeVoiceBtn.disabled = true;
      transcribeSpinner.classList.remove("d-none");
      transcribeIcon.classList.add("d-none");
      transcribeLabel.textContent = "Transcribing & filling…";
      setVoiceStatus("Analysing", "text-bg-info");

      var extension = "webm";
      if (voiceBlob.type.indexOf("ogg") !== -1) extension = "ogg";
      else if (voiceBlob.type.indexOf("mp4") !== -1) extension = "m4a";
      var data = new FormData();
      data.append("audio", voiceBlob, "voice-note." + extension);

      fetch("/api/voice_note", { method: "POST", body: data })
        .then(function (res) {
          return res.json().catch(function () { return {}; }).then(function (payload) {
            if (!res.ok) throw new Error(payload.error || "Could not process the voice note.");
            return payload;
          });
        })
        .then(function (payload) {
          var fields = payload.fields || {};
          var residentInput = document.getElementById("resident_name");
          var blockInput = document.getElementById("block_number");
          var streetInput = document.getElementById("street_name");
          var unitInput = document.getElementById("unit_number");
          var postalInput = document.getElementById("postal_code");
          var observationInput = document.getElementById("report_text");
          var incidentInput = document.getElementById("incident_time");
          var hasExisting = [residentInput, blockInput, streetInput, unitInput, postalInput, observationInput].some(function (el) {
            return el && el.value.trim();
          });
          var shouldFill = true;
          if (hasExisting) {
            shouldFill = window.confirm(
              "Replace the details currently in the form with the fields from this voice note?"
            );
          }
          if (shouldFill) {
            if (fields.resident_name && residentInput) residentInput.value = fields.resident_name;
            if (fields.block_number && blockInput) blockInput.value = fields.block_number;
            if (fields.street_name && streetInput) streetInput.value = fields.street_name;
            if (fields.unit_number && unitInput) unitInput.value = fields.unit_number.replace(/^#\s*/, "");
            if (fields.postal_code && postalInput) postalInput.value = fields.postal_code;
            if (fields.observation && observationInput) observationInput.value = fields.observation;
            if (fields.incident_time && incidentInput) incidentInput.value = fields.incident_time;
          }

          voiceTranscript.textContent = payload.transcript || "";
          voiceLanguage.textContent = payload.source_language || "Unknown";
          if (payload.english_translation) {
            voiceTranslation.textContent = payload.english_translation;
            voiceTranslationWrap.classList.remove("d-none");
          } else {
            voiceTranslation.textContent = "";
            voiceTranslationWrap.classList.add("d-none");
          }
          voiceResult.classList.remove("d-none");
          setVoiceStatus(
            shouldFill ? "Fields filled" : "Transcript ready",
            "text-bg-success"
          );
          if (shouldFill) showToast("Voice note transcribed and fields filled.", "success");
        })
        .catch(function (err) {
          setVoiceStatus("Error", "text-bg-danger");
          setVoiceAlert(err.message || "Could not process the voice note.");
        })
        .finally(function () {
          transcribeVoiceBtn.disabled = false;
          transcribeSpinner.classList.add("d-none");
          transcribeIcon.classList.remove("d-none");
          transcribeLabel.textContent = "Transcribe & fill fields";
        });
    });

    window.addEventListener("beforeunload", stopVoiceTracks);
  }

  var form = document.getElementById("reportForm");
  if (form) {
    var alertBox = document.getElementById("reportAlert");
    var resultBox = document.getElementById("reportResult");
    var footer = document.getElementById("reportFooter");
    var submitBtn = document.getElementById("submitReportBtn");
    var spinner = document.getElementById("submitSpinner");
    var submitIcon = document.getElementById("submitIcon");
    var submitLabel = document.getElementById("submitLabel");

    var incidentInput = document.getElementById("incident_time");
    if (incidentInput && !incidentInput.value) {
      var now = new Date();
      now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
      incidentInput.value = now.toISOString().slice(0, 16);
    }

    function setAlert(message) {
      alertBox.textContent = message;
      alertBox.classList.remove("d-none");
    }

    function clearAlert() {
      alertBox.textContent = "";
      alertBox.classList.add("d-none");
    }

    function setLoading(isLoading) {
      submitBtn.disabled = isLoading;
      spinner.classList.toggle("d-none", !isLoading);
      submitIcon.classList.toggle("d-none", isLoading);
      submitLabel.textContent = isLoading ? "Analysing report…" : "Submit report";
    }

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      clearAlert();
      if (!form.checkValidity()) {
        form.reportValidity();
        return;
      }
      var formData = new FormData(form);
      if (typeof voiceBlob !== "undefined" && voiceBlob && voiceBlob.size) {
        var voiceExtension = "webm";
        if (voiceBlob.type.indexOf("ogg") !== -1) voiceExtension = "ogg";
        else if (voiceBlob.type.indexOf("mp4") !== -1) voiceExtension = "m4a";
        formData.append("voice_note", voiceBlob, "voice-note." + voiceExtension);
      }
      setLoading(true);
      fetch(form.getAttribute("action") || "/submit_report", {
        method: "POST",
        body: formData,
        headers: { "X-Requested-With": "fetch" }
      })
        .then(function (res) {
          return res.json().catch(function () {
            return {};
          }).then(function (payload) {
            if (!res.ok) throw new Error(payload.error || "Unable to process this report.");
            return payload;
          });
        })
        .then(function (payload) {
          form.classList.add("d-none");
          footer.classList.remove("d-none");
          resultBox.classList.remove("d-none");
          renderResult(resultBox, payload);
          resultBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
          if (payload.emergency) {
            var emergencyEl = document.getElementById("emergencyModal");
            if (emergencyEl) bootstrap.Modal.getOrCreateInstance(emergencyEl).show();
          }
          showToast("Report saved and triaged.", "success");
        })
        .catch(function (err) {
          setAlert(err.message || "Something went wrong. Please try again.");
        })
        .finally(function () {
          setLoading(false);
        });
    });
  }

  document.addEventListener("click", function (event) {
    if (event.target.closest("a, button, input, select, textarea, label")) return;
    var selection = window.getSelection ? String(window.getSelection()).trim() : "";
    if (selection) return;
    var row = event.target.closest("[data-href]");
    if (row) window.location.href = row.getAttribute("data-href");
  });

  function updateReportStatus(btn, reportId, status) {
    if (btn) btn.disabled = true;
    fetch("/reports/" + reportId + "/status", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: status })
    })
      .then(function (res) {
        return res.json().catch(function () {
          return {};
        }).then(function (payload) {
          if (!res.ok) throw new Error(payload.error || "Could not update this case.");
          return payload;
        });
      })
      .then(function () {
        showToast("Status updated to " + status + ".", "success");
        window.location.reload();
      })
      .catch(function (err) {
        showToast(err.message || "Could not update this case.", "danger");
        if (btn) btn.disabled = false;
      });
  }

  document.addEventListener("click", function (event) {
    var btn = event.target.closest("[data-status-action]");
    if (!btn) return;
    var reportId = btn.getAttribute("data-report-id");
    var status = btn.getAttribute("data-status");
    if (status === "Resolved") {
      var resolveModal = document.getElementById("resolveModal");
      if (resolveModal) {
        var resolveConfirmBtn = document.getElementById("resolveConfirmBtn");
        var resolveCaseLabel = document.getElementById("resolveCaseLabel");
        if (resolveCaseLabel) resolveCaseLabel.textContent = "#" + reportId;
        if (resolveConfirmBtn) {
          resolveConfirmBtn.setAttribute("data-report-id", reportId);
          resolveConfirmBtn.disabled = false;
        }
        bootstrap.Modal.getOrCreateInstance(resolveModal).show();
        return;
      }
    }
    updateReportStatus(btn, reportId, status);
  });

  var resolveConfirmBtnEl = document.getElementById("resolveConfirmBtn");
  if (resolveConfirmBtnEl) {
    resolveConfirmBtnEl.addEventListener("click", function () {
      var reportId = resolveConfirmBtnEl.getAttribute("data-report-id");
      if (!reportId) return;
      updateReportStatus(resolveConfirmBtnEl, reportId, "Resolved");
    });
  }

  document.querySelectorAll("[data-require-org-form]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (form.querySelectorAll('input[name="organisation_ids"]:checked').length === 0) {
        event.preventDefault();
        showToast(
          form.getAttribute("data-require-org-error") || "Select at least one organisation.",
          "danger"
        );
      }
    });
  });

  var assignModal = document.getElementById("assignModal");
  if (assignModal) {
    var assignForm = document.getElementById("assignForm");
    var assignModalTitle = document.getElementById("assignModalTitle");
    var assignModalActionText = document.getElementById("assignModalActionText");
    var assignModalSuffix = document.getElementById("assignModalSuffix");
    var assignModalNote = document.getElementById("assignModalNote");
    var assignCaseLabel = document.getElementById("assignCaseLabel");
    var assignSubmit = document.getElementById("assignSubmitBtn");
    assignModal.addEventListener("show.bs.modal", function (event) {
      var trigger = event.relatedTarget;
      if (!trigger || !assignForm) return;
      var reportId = trigger.getAttribute("data-report-id");
      var assigned = (trigger.getAttribute("data-assigned-orgs") || "").split(",").filter(Boolean);
      var confirming = trigger.getAttribute("data-report-status") === "Pending Review";
      assignForm.setAttribute("data-report-id", reportId);
      assignForm.setAttribute("data-confirming", confirming ? "true" : "false");
      if (assignModalTitle) assignModalTitle.textContent = confirming ? "Confirm and assign" : "Reassign case";
      if (assignModalActionText) assignModalActionText.textContent = confirming ? "Confirm and assign report" : "Select which organisations should follow up case";
      if (assignModalSuffix) assignModalSuffix.textContent = confirming ? "Choose one, several, or all four organisations." : "You can choose one, several, or all four.";
      if (assignModalNote) assignModalNote.textContent = confirming ? "Select at least one organisation to confirm this report as a case." : "Clearing every box moves the case back to Pending Review.";
      if (assignCaseLabel) assignCaseLabel.textContent = "#" + reportId;
      if (assignSubmit) {
        assignSubmit.textContent = confirming ? "Confirm and assign" : "Save assignment";
        assignSubmit.disabled = false;
      }
      assignForm.querySelectorAll('input[name="organisation_ids"]').forEach(function (checkbox) {
        checkbox.checked = assigned.indexOf(checkbox.value) !== -1;
      });
    });
    if (assignForm) {
      assignForm.addEventListener("submit", function (event) {
        event.preventDefault();
        var reportId = assignForm.getAttribute("data-report-id");
        var confirming = assignForm.getAttribute("data-confirming") === "true";
        var ids = [];
        assignForm.querySelectorAll('input[name="organisation_ids"]:checked').forEach(function (checkbox) {
          ids.push(parseInt(checkbox.value, 10));
        });
        if (confirming && ids.length === 0) {
          showToast("Select at least one organisation to confirm this report as a case.", "danger");
          return;
        }
        if (assignSubmit) assignSubmit.disabled = true;
        fetch("/reports/" + reportId + "/assign", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ organisation_ids: ids })
        })
          .then(function (res) {
            return res.json().catch(function () {
              return {};
            }).then(function (payload) {
              if (!res.ok) throw new Error(payload.error || "Could not save this assignment.");
              return payload;
            });
          })
          .then(function () {
            showToast(confirming ? "Report confirmed as a case and assigned." : "Assignment saved.", "success");
            window.location.reload();
          })
          .catch(function (err) {
            showToast(err.message || "Could not save this assignment.", "danger");
            if (assignSubmit) assignSubmit.disabled = false;
          });
      });
    }
  }

  var urgencyModal = document.getElementById("urgencyModal");
  if (urgencyModal) {
    var urgencyForm = document.getElementById("urgencyForm");
    var urgencySelect = document.getElementById("urgencySelect");
    var urgencyCaseLabel = document.getElementById("urgencyCaseLabel");
    var urgencySubmit = document.getElementById("urgencySubmitBtn");
    urgencyModal.addEventListener("show.bs.modal", function (event) {
      var trigger = event.relatedTarget;
      if (!trigger || !urgencyForm) return;
      var reportId = trigger.getAttribute("data-report-id");
      var current = trigger.getAttribute("data-urgency") || "";
      urgencyForm.setAttribute("data-report-id", reportId);
      if (urgencyCaseLabel) urgencyCaseLabel.textContent = "#" + reportId;
      if (urgencySelect) urgencySelect.value = current;
      if (urgencySubmit) urgencySubmit.disabled = false;
    });
    if (urgencyForm) {
      urgencyForm.addEventListener("submit", function (event) {
        event.preventDefault();
        var reportId = urgencyForm.getAttribute("data-report-id");
        var score = urgencySelect ? parseInt(urgencySelect.value, 10) : NaN;
        if (!score || score < 1 || score > 10) {
          showToast("Choose an urgency score from 1 to 10.", "danger");
          return;
        }
        if (urgencySubmit) urgencySubmit.disabled = true;
        fetch("/reports/" + reportId + "/urgency", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ urgency_score: score })
        })
          .then(function (res) {
            return res.json().catch(function () {
              return {};
            }).then(function (payload) {
              if (!res.ok) throw new Error(payload.error || "Could not update this urgency.");
              return payload;
            });
          })
          .then(function () {
            showToast("Urgency updated.", "success");
            window.location.reload();
          })
          .catch(function (err) {
            showToast(err.message || "Could not update this urgency.", "danger");
            if (urgencySubmit) urgencySubmit.disabled = false;
          });
      });
    }
  }

  var testAiBtn = document.getElementById("testAiBtn");
  if (testAiBtn) {
    testAiBtn.addEventListener("click", function () {
      var box = document.getElementById("testAiResult");
      var original = testAiBtn.innerHTML;
      testAiBtn.disabled = true;
      testAiBtn.textContent = "Testing…";
      if (box) {
        box.classList.remove("d-none", "alert-success", "alert-warning", "alert-danger");
        box.classList.add("alert-light");
        box.textContent = "Contacting DashScope…";
      }
      fetch("/api/test_ai")
        .then(function (res) {
          return res.json();
        })
        .then(function (payload) {
          if (!box) return;
          box.classList.remove("alert-light", "alert-success", "alert-warning", "alert-danger");
          box.classList.add(
            payload.ok ? "alert-success" : payload.mode === "demo" ? "alert-warning" : "alert-danger"
          );
          box.textContent = payload.line || payload.message || (payload.ok ? "Connection OK." : "Connection failed.");
          var badge = document.getElementById("aiStatusBadge");
          if (badge) {
            badge.classList.remove("text-bg-success", "text-bg-warning", "text-bg-danger", "text-dark");
            if (payload.ok) {
              badge.classList.add("text-bg-success");
              badge.textContent = "Connected";
            } else if (payload.mode === "demo") {
              badge.classList.add("text-bg-warning", "text-dark");
              badge.textContent = "Demo mode";
            } else {
              badge.classList.add("text-bg-danger");
              badge.textContent = "Connection failed";
            }
          }
        })
        .catch(function (err) {
          if (!box) return;
          box.classList.remove("alert-light");
          box.classList.add("alert-danger");
          box.textContent = "Request failed: " + err.message;
        })
        .finally(function () {
          testAiBtn.disabled = false;
          testAiBtn.innerHTML = original;
        });
    });
  }

  var ttsButtons = Array.prototype.slice.call(document.querySelectorAll("[data-tts-target]"));
  var ttsSupported = "speechSynthesis" in window && typeof window.SpeechSynthesisUtterance === "function";
  if (ttsButtons.length && ttsSupported) {
    var activeTtsButton = null;

    var TTS_VOICE_PREFERENCES = {
      en: ["en-sg", "en-gb", "en-us", "en"],
      zh: ["zh-cn", "zh-hans", "cmn", "zh-sg", "zh-tw"]
    };

    function pickVoice(lang) {
      var voices = window.speechSynthesis.getVoices() || [];
      var wanted = (lang || "en-SG").replace("_", "-").toLowerCase();
      var base = wanted.split("-")[0];
      var preferred = TTS_VOICE_PREFERENCES[base] ? TTS_VOICE_PREFERENCES[base].slice() : [wanted, base];
      if (preferred.indexOf(wanted) === -1) preferred.unshift(wanted);
      for (var p = 0; p < preferred.length; p++) {
        for (var v = 0; v < voices.length; v++) {
          var voiceLang = (voices[v].lang || "").replace("_", "-").toLowerCase();
          if (voiceLang === preferred[p] || voiceLang.indexOf(preferred[p] + "-") === 0) {
            return voices[v];
          }
        }
      }
      return null;
    }

    function setTtsButtonState(button, speaking) {
      button.classList.toggle("is-speaking", speaking);
      button.setAttribute("aria-pressed", speaking ? "true" : "false");
      var name = button.getAttribute("data-tts-name") || "text";
      button.setAttribute("aria-label", (speaking ? "Stop reading " : "Listen to ") + name);
      button.title = speaking ? "Stop" : "Listen";
      var icon = button.querySelector("i");
      if (icon) icon.className = speaking ? "bi bi-stop-fill" : "bi bi-volume-up";
    }

    function stopTts() {
      var previous = activeTtsButton;
      activeTtsButton = null;
      if (window.speechSynthesis.speaking || window.speechSynthesis.pending) {
        window.speechSynthesis.cancel();
      }
      if (previous) setTtsButtonState(previous, false);
    }

    ttsButtons.forEach(function (button) {
      button.hidden = false;
      button.addEventListener("click", function () {
        if (activeTtsButton === button) {
          stopTts();
          return;
        }
        stopTts();
        var target = document.getElementById(button.getAttribute("data-tts-target"));
        var text = target ? (target.textContent || "").replace(/\s+/g, " ").trim() : "";
        if (!text) return;
        var utterance = new SpeechSynthesisUtterance(text);
        var lang = button.getAttribute("data-tts-lang") || "en-SG";
        var voice = pickVoice(lang);
        if (voice) {
          utterance.voice = voice;
          utterance.lang = voice.lang;
        } else {
          utterance.lang = lang;
        }
        utterance.onend = function () {
          if (activeTtsButton === button) {
            activeTtsButton = null;
            setTtsButtonState(button, false);
          }
        };
        utterance.onerror = function (event) {
          if (activeTtsButton !== button) return;
          activeTtsButton = null;
          setTtsButtonState(button, false);
          if (event.error && event.error !== "canceled" && event.error !== "interrupted") {
            showToast("Text-to-speech is unavailable on this device.", "danger");
          }
        };
        activeTtsButton = button;
        setTtsButtonState(button, true);
        window.speechSynthesis.speak(utterance);
      });
    });

    window.addEventListener("pagehide", stopTts);
  }
})();
