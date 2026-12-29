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

  var I18N = {
    en: {
      languageLabel: "Language",
      homePageTitle: "Community reporting · Elderconnect",
      homeTitle: "Report a neighbour in need",
      homeHeading: "Log a report or register an elderly resident",
      homeDescription: "Share what you observed, or register an elderly resident so future reports at the same address build a shared profile for coordinators.",
      homeLogNewReport: "Log New Report",
      homeRegisterElderly: "Register an Elderly",
      reportPageTitle: "Log a report · Elderconnect",
      breadcrumbHome: "Home",
      breadcrumbLogNewReport: "Log new report",
      reportTitle: "Log a report",
      reportSubtitle: "Provide us with any details you know. Qwen AI will assess urgency for the coordinator team.",
      voiceNoteLabel: "Voice note",
      optionalLabel: "Optional",
      voiceHelp: "Record a voice in any language. Please include the elderly resident's name. Their full address, remember to include, block number, street name, unit number and postal code. Tell us what you observed, any medical conditions the elderly has, or any information you think is important. Press the red button to start recording.",
      startRecording: "Start recording",
      stopRecording: "Stop recording",
      upToTwoMinutes: "Up to 2 minutes.",
      transcribeButton: "Transcribe & fill fields",
      discardButton: "Discard",
      transcriptLabel: "Transcript",
      detectedLanguage: "Detected language:",
      unknownLabel: "Unknown",
      englishTranslation: "English translation",
      residentNameLabel: "Resident's name",
      residentNamePlaceholder: "e.g. Mdm Lim Siew Lan",
      blockLabel: "Blk Number",
      blockPlaceholder: "e.g. 12",
      streetLabel: "Street Name",
      streetPlaceholder: "e.g. Bedok North Ave 3",
      unitLabel: "Unit Number",
      unitPlaceholder: "e.g. 04-21",
      unitPatternTitle: "Enter the unit number as level-unit, for example 04-21",
      postalLabel: "Postal Code",
      postalPlaceholder: "e.g. 460012",
      postalPatternTitle: "Enter the 6-digit Singapore postal code",
      addressHelp: "Please fill in all 4 fields. Example: Blk 12 Bedok North Ave 3 #04-21 Singapore 460012. This helps match the report to the right elderly profile.",
      incidentTimeLabel: "When did it happen?",
      reportTextLabel: "What did you observe?",
      reportTextPlaceholder: "e.g. I heard shouting and a cry for help from the unit. The corridor smells strongly and her newspapers have piled up for three days.",
      whatToInclude: "What to include",
      includeWho: "Who the report is about and where they live.",
      includeConditions: "Any medical conditions the elderly has, such as dementia, impaired mobility, and chronic illnesses",
      includeSignals: "Specific signals: shouting, strong smells, inactivity, falls.",
      submitReport: "Submit report",
      submitAnother: "Submit another report",
      immediateDanger: "Immediate danger?",
      dangerBefore: "If someone is in immediate danger, call ",
      dangerAfter: " now. Do not wait for this report to be reviewed.",
      possibleEmergency: "Possible emergency",
      emergencyLead: "This report may describe a life-threatening emergency.",
      emergencyCallBefore: "If someone is in immediate danger, call ",
      emergencyCallAfter: " for an emergency ambulance now. Do not wait for a coordinator to respond.",
      emergencySaved: "Your report has been saved so the coordinator team can follow up.",
      call995: "Call 995",
      understandButton: "I understand",
      ttsListen: "Listen",
      ttsStop: "Stop",
      ttsListenTo: "Listen to",
      ttsStopReading: "Stop reading",
      ttsUnavailable: "Voice not available for this language on this device."
    },
    zh: {
      languageLabel: "语言",
      homePageTitle: "社区报告 · Elderconnect",
      homeTitle: "为有需要的邻居报告情况",
      homeHeading: "记录报告或登记年长居民",
      homeDescription: "分享您观察到的情况，或登记年长居民，以便同一地址的后续报告为协调员建立共享档案。",
      homeLogNewReport: "记录新报告",
      homeRegisterElderly: "登记年长居民",
      reportPageTitle: "记录报告 · Elderconnect",
      breadcrumbHome: "首页",
      breadcrumbLogNewReport: "记录新报告",
      reportTitle: "记录报告",
      reportSubtitle: "请提供您知道的所有详情。Qwen AI 将为协调团队评估紧急程度。",
      voiceNoteLabel: "语音备注",
      optionalLabel: "可选",
      voiceHelp: "请用任何语言录制语音。请说出这位年长居民的名字，并提供他们的完整地址，记得包括楼号、街名、单位号和邮政编码。请告诉我们您观察到了什么、这位年长者有哪些健康状况，或任何您认为重要的信息。请按红色按钮开始录音。",
      startRecording: "开始录音",
      stopRecording: "停止录音",
      upToTwoMinutes: "最多 2 分钟。",
      transcribeButton: "转写并填写字段",
      discardButton: "丢弃",
      transcriptLabel: "转录文本",
      detectedLanguage: "检测到的语言：",
      unknownLabel: "未知",
      englishTranslation: "英文翻译",
      residentNameLabel: "居民姓名",
      residentNamePlaceholder: "例如：林秀兰女士",
      blockLabel: "楼号",
      blockPlaceholder: "例如：12",
      streetLabel: "街名",
      streetPlaceholder: "例如：Bedok North Ave 3",
      unitLabel: "单位号",
      unitPlaceholder: "例如：04-21",
      unitPatternTitle: "请输入单位号，格式为楼层-单位，例如 04-21",
      postalLabel: "邮政编码",
      postalPlaceholder: "例如：460012",
      postalPatternTitle: "请输入 6 位新加坡邮政编码",
      addressHelp: "请填写全部 4 个字段。例如：Blk 12 Bedok North Ave 3 #04-21 Singapore 460012。这有助于将报告匹配到正确的年长居民档案。",
      incidentTimeLabel: "事情发生在什么时候？",
      reportTextLabel: "您观察到了什么？",
      reportTextPlaceholder: "例如：我听到单位里传来喊叫声和求救声。走廊有很浓的异味，她的报纸已经堆积了三天。",
      whatToInclude: "应包含的内容",
      includeWho: "报告的对象是谁，以及他们住在哪里。",
      includeConditions: "年长者的任何健康状况，例如失智症、行动不便和慢性疾病",
      includeSignals: "具体迹象：喊叫、强烈异味、不活动、跌倒。",
      submitReport: "提交报告",
      submitAnother: "提交另一份报告",
      immediateDanger: "立即有危险？",
      dangerBefore: "如果有人正处于紧急危险中，请立即拨打 ",
      dangerAfter: "。不要等待这份报告被审核。",
      possibleEmergency: "可能的紧急情况",
      emergencyLead: "这份报告可能描述危及生命的紧急情况。",
      emergencyCallBefore: "如果有人正处于紧急危险中，请立即拨打 ",
      emergencyCallAfter: " 呼叫紧急救护车。不要等待协调员回复。",
      emergencySaved: "您的报告已保存，协调团队可以跟进。",
      call995: "拨打 995",
      understandButton: "我明白",
      ttsListen: "收听",
      ttsStop: "停止",
      ttsListenTo: "收听",
      ttsStopReading: "停止朗读",
      ttsUnavailable: "此设备上没有所选语言的语音。"
    },
    ms: {
      languageLabel: "Bahasa",
      homePageTitle: "Pelaporan komuniti · Elderconnect",
      homeTitle: "Laporkan jiran yang memerlukan bantuan",
      homeHeading: "Laporkan insiden atau daftarkan warga emas",
      homeDescription: "Kongsi apa yang anda lihat, atau daftarkan warga emas supaya laporan akan datang di alamat yang sama membina profil bersama untuk penyelaras.",
      homeLogNewReport: "Laporkan Insiden Baharu",
      homeRegisterElderly: "Daftarkan Warga Emas",
      reportPageTitle: "Laporkan insiden · Elderconnect",
      breadcrumbHome: "Utama",
      breadcrumbLogNewReport: "Laporkan insiden baharu",
      reportTitle: "Laporkan insiden",
      reportSubtitle: "Berikan sebarang butiran yang anda tahu. Qwen AI akan menilai tahap kecemasan untuk pasukan penyelaras.",
      voiceNoteLabel: "Nota suara",
      optionalLabel: "Pilihan",
      voiceHelp: "Rakam suara dalam apa-apa bahasa. Sila sertakan nama penduduk warga emas. Alamat penuh mereka, ingat untuk sertakan, nombor blok, nama jalan, nombor unit dan poskod. Beritahu kami apa yang anda lihat, sebarang keadaan perubatan warga emas itu, atau apa-apa maklumat yang anda fikir penting. Tekan butang merah untuk mula merakam.",
      startRecording: "Mula merakam",
      stopRecording: "Hentikan rakaman",
      upToTwoMinutes: "Sehingga 2 minit.",
      transcribeButton: "Transkripsi & isi ruangan",
      discardButton: "Buang",
      transcriptLabel: "Transkrip",
      detectedLanguage: "Bahasa dikesan:",
      unknownLabel: "Tidak diketahui",
      englishTranslation: "Terjemahan bahasa Inggeris",
      residentNameLabel: "Nama penduduk",
      residentNamePlaceholder: "cth. Puan Lim Siew Lan",
      blockLabel: "Nombor Blok",
      blockPlaceholder: "cth. 12",
      streetLabel: "Nama Jalan",
      streetPlaceholder: "cth. Bedok North Ave 3",
      unitLabel: "Nombor Unit",
      unitPlaceholder: "cth. 04-21",
      unitPatternTitle: "Masukkan nombor unit sebagai tingkat-unit, contohnya 04-21",
      postalLabel: "Poskod",
      postalPlaceholder: "cth. 460012",
      postalPatternTitle: "Masukkan poskod Singapura 6 digit",
      addressHelp: "Sila isi kesemua 4 ruangan. Contoh: Blk 12 Bedok North Ave 3 #04-21 Singapura 460012. Ini membantu memadankan laporan dengan profil warga emas yang betul.",
      incidentTimeLabel: "Bila ia berlaku?",
      reportTextLabel: "Apa yang anda perhatikan?",
      reportTextPlaceholder: "cth. Saya mendengar jeritan dan seruan minta tolong dari unit itu. Koridor berbau kuat dan surat khabarnya bertimbun selama tiga hari.",
      whatToInclude: "Apa yang perlu disertakan",
      includeWho: "Siapa yang dilaporkan dan di mana mereka tinggal.",
      includeConditions: "Sebarang keadaan perubatan warga emas, seperti demensia, mobiliti terjejas dan penyakit kronik",
      includeSignals: "Isyarat khusus: jeritan, bau kuat, tidak aktif, jatuh.",
      submitReport: "Hantar laporan",
      submitAnother: "Hantar laporan lain",
      immediateDanger: "Bahaya segera?",
      dangerBefore: "Jika seseorang berada dalam bahaya segera, hubungi ",
      dangerAfter: " sekarang. Jangan tunggu laporan ini disemak.",
      possibleEmergency: "Kemungkinan kecemasan",
      emergencyLead: "Laporan ini mungkin menerangkan kecemasan yang mengancam nyawa.",
      emergencyCallBefore: "Jika seseorang berada dalam bahaya segera, hubungi ",
      emergencyCallAfter: " untuk ambulans kecemasan sekarang. Jangan tunggu penyelaras membalas.",
      emergencySaved: "Laporan anda telah disimpan supaya pasukan penyelaras boleh membuat susulan.",
      call995: "Hubungi 995",
      understandButton: "Saya faham",
      ttsListen: "Dengar",
      ttsStop: "Berhenti",
      ttsListenTo: "Dengar",
      ttsStopReading: "Hentikan bacaan",
      ttsUnavailable: "Suara untuk bahasa ini tidak tersedia pada peranti ini."
    },
    ta: {
      languageLabel: "மொழி",
      homePageTitle: "சமூகப் புகாரளிப்பு · Elderconnect",
      homeTitle: "உதவி தேவைப்படும் அண்டை வீட்டாரைப் புகாரளிக்கவும்",
      homeHeading: "புகாரைப் பதிவு செய்யவும் அல்லது முதியவரைப் பதிவு செய்யவும்",
      homeDescription: "நீங்கள் கண்டதைப் பகிரவும், அல்லது முதியவரைப் பதிவு செய்யவும்; அதே முகவரியில் வரும் புகார்கள் ஒருங்கிணைப்பாளர்களுக்குப் பொதுவான சுயவிவரத்தை உருவாக்கும்.",
      homeLogNewReport: "புதிய புகாரைப் பதிவு செய்யவும்",
      homeRegisterElderly: "முதியவரைப் பதிவு செய்யவும்",
      reportPageTitle: "புகாரைப் பதிவு செய்யவும் · Elderconnect",
      breadcrumbHome: "முகப்பு",
      breadcrumbLogNewReport: "புதிய புகாரைப் பதிவு செய்யவும்",
      reportTitle: "புகாரைப் பதிவு செய்யவும்",
      reportSubtitle: "உங்களுக்குத் தெரிந்த விவரங்களை வழங்கவும். Qwen AI ஒருங்கிணைப்புக் குழுவிற்கு அவசரத்தை மதிப்பிடும்.",
      voiceNoteLabel: "குரல் குறிப்பு",
      optionalLabel: "விருப்பத்திற்குரியது",
      voiceHelp: "எந்த மொழியிலும் குரலைப் பதிவு செய்யவும். முதிய குடியிருப்பாளரின் பெயரைச் சேர்க்கவும். அவர்களின் முழு முகவரி—தொகுதி எண், தெரு பெயர், யூனிட் எண் மற்றும் அஞ்சல் குறியீட்டைச் சேர்க்க நினைவில் கொள்ளவும். நீங்கள் கண்டதை, முதியவருக்கு உள்ள மருத்துவ நிலைகளை அல்லது முக்கியமான தகவல்களை எங்களிடம் சொல்லவும். பதிவு செய்ய சிவப்பு பொத்தானை அழுத்தவும்.",
      startRecording: "பதிவு செய்யத் தொடங்கு",
      stopRecording: "பதிவை நிறுத்து",
      upToTwoMinutes: "அதிகபட்சம் 2 நிமிடங்கள்.",
      transcribeButton: "படியெடுத்து புலங்களை நிரப்பு",
      discardButton: "நிராகரி",
      transcriptLabel: "படியெழுத்து",
      detectedLanguage: "கண்டறியப்பட்ட மொழி:",
      unknownLabel: "தெரியவில்லை",
      englishTranslation: "ஆங்கில மொழிபெயர்ப்பு",
      residentNameLabel: "குடியிருப்பாளரின் பெயர்",
      residentNamePlaceholder: "எ.கா. திருமதி லிம் சியூ லான்",
      blockLabel: "தொகுதி எண்",
      blockPlaceholder: "எ.கா. 12",
      streetLabel: "தெரு பெயர்",
      streetPlaceholder: "எ.கா. Bedok North Ave 3",
      unitLabel: "யூனிட் எண்",
      unitPlaceholder: "எ.கா. 04-21",
      unitPatternTitle: "அடுக்கு-யூனிட் வடிவில் யூனிட் எண்ணை உள்ளிடவும், எ.கா. 04-21",
      postalLabel: "அஞ்சல் குறியீடு",
      postalPlaceholder: "எ.கா. 460012",
      postalPatternTitle: "6 இலக்க சிங்கப்பூர் அஞ்சல் குறியீட்டை உள்ளிடவும்",
      addressHelp: "தயவுசெய்து 4 புலங்களையும் நிரப்பவும். எடுத்துக்காட்டு: Blk 12 Bedok North Ave 3 #04-21 சிங்கப்பூர் 460012. இது புகாரைச் சரியான முதியவர் சுயவிவரத்துடன் பொருத்த உதவுகிறது.",
      incidentTimeLabel: "எப்போது நடந்தது?",
      reportTextLabel: "நீங்கள் என்ன கவனித்தீர்கள்?",
      reportTextPlaceholder: "எ.கா. அந்த யூனிட்டிலிருந்து கூச்சலும் உதவிக்கான அழுகையும் கேட்டேன். நடைபாதையில் கடுமையான வாடை, அவரது செய்தித்தாள்கள் மூன்று நாட்களாக குவிந்துள்ளன.",
      whatToInclude: "சேர்க்க வேண்டியவை",
      includeWho: "புகார் யாரைப் பற்றியது, அவர்கள் எங்கே வசிக்கிறார்கள்.",
      includeConditions: "முதியவருக்கு உள்ள மருத்துவ நிலைகள், அறிவாற்றல் குறைபாடு, நடமாட்டக் குறைபாடு மற்றும் நீண்டகால நோய்கள் போன்றவை",
      includeSignals: "குறிப்பிட்ட அறிகுறிகள்: கூச்சல், கடும் வாடை, செயல்படாமை, விழுதல்.",
      submitReport: "புகாரைச் சமர்ப்பிக்கவும்",
      submitAnother: "மற்றொரு புகாரைச் சமர்ப்பிக்கவும்",
      immediateDanger: "உடனடி ஆபத்தா?",
      dangerBefore: "யாராவது உடனடி ஆபத்தில் இருந்தால், இப்போதே ",
      dangerAfter: " ஐ அழைக்கவும். இந்தப் புகார் மதிப்பாய்வு செய்யப்படும் வரை காத்திருக்க வேண்டாம்.",
      possibleEmergency: "சாத்தியமான அவசரநிலை",
      emergencyLead: "இந்தப் புகார் உயிருக்கு ஆபத்தான அவசரநிலையை விவரிக்கலாம்.",
      emergencyCallBefore: "யாராவது உடனடி ஆபத்தில் இருந்தால், அவசர ஆம்புலன்ஸுக்கு இப்போதே ",
      emergencyCallAfter: " ஐ அழைக்கவும். ஒருங்கிணைப்பாளர் பதிலளிக்கக் காத்திருக்க வேண்டாம்.",
      emergencySaved: "உங்கள் புகார் சேமிக்கப்பட்டது; ஒருங்கிணைப்புக் குழு தொடர்ந்து நடவடிக்கை எடுக்க முடியும்.",
      call995: "995 ஐ அழைக்கவும்",
      understandButton: "புரிகிறது",
      ttsListen: "கேள்",
      ttsStop: "நிறுத்து",
      ttsListenTo: "கேட்க",
      ttsStopReading: "வாசிப்பை நிறுத்து",
      ttsUnavailable: "இந்தச் சாதனத்தில் இந்த மொழிக்கான குரல் இல்லை."
    }
  };
  var TEXT_LANG_ALIAS = { yue: "zh", nan: "zh", teo: "zh" };
  var HTML_LANG = { en: "en", zh: "zh-CN", ms: "ms-MY", ta: "ta-IN", yue: "zh-HK", nan: "zh-CN", teo: "zh-CN" };
  var TTS_LANG_CONFIG = {
    en: { lang: "en-SG", prefs: ["en-sg", "en-gb", "en-us", "en"] },
    zh: { lang: "zh-CN", prefs: ["zh-cn", "zh-hans", "cmn", "zh-sg", "zh-tw"] },
    ms: { lang: "ms-MY", prefs: ["ms-my", "ms"] },
    ta: { lang: "ta-IN", prefs: ["ta-in", "ta-sg", "ta"] },
    yue: { lang: "zh-HK", prefs: ["zh-hk", "yue", "yue-hant-hk", "zh-yue"] },
    nan: { lang: "nan", prefs: [] },
    teo: { lang: "teo", prefs: [] }
  };

  var ttsButtons = Array.prototype.slice.call(document.querySelectorAll("[data-tts-target]"));
  var ttsSupported = "speechSynthesis" in window && typeof window.SpeechSynthesisUtterance === "function";
  var languageSelect = document.getElementById("languageSelect");
  var activeTtsButton = null;
  var currentLanguage = "en";

  function currentDict() {
    return I18N[TEXT_LANG_ALIAS[currentLanguage] || currentLanguage] || I18N.en;
  }

  function pickVoiceForLanguage(langCode) {
    var config = TTS_LANG_CONFIG[langCode] || TTS_LANG_CONFIG.en;
    if (!config.prefs.length) return null;
    var voices = window.speechSynthesis.getVoices() || [];
    var preferred = config.prefs.slice();
    var base = (config.lang || "").replace("_", "-").toLowerCase().split("-")[0];
    if (preferred.indexOf(base) === -1) preferred.push(base);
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

  function languageVoiceUnavailable() {
    var config = TTS_LANG_CONFIG[currentLanguage] || TTS_LANG_CONFIG.en;
    if (!config.prefs.length) return true;
    var voices = window.speechSynthesis.getVoices() || [];
    if (!voices.length) return false;
    return !pickVoiceForLanguage(currentLanguage);
  }

  function setTtsButtonState(button, speaking) {
    var dict = currentDict();
    button.classList.toggle("is-speaking", speaking);
    button.setAttribute("aria-pressed", speaking ? "true" : "false");
    var name = button.getAttribute("data-tts-name") || "text";
    button.setAttribute("aria-label", (speaking ? dict.ttsStopReading : dict.ttsListenTo) + " " + name);
    button.title = speaking ? dict.ttsStop : dict.ttsListen;
    var icon = button.querySelector("i");
    if (icon) icon.className = speaking ? "bi bi-stop-fill" : "bi bi-volume-up";
  }

  function updateTtsForLanguage() {
    if (!ttsButtons.length || !ttsSupported) return;
    var dict = currentDict();
    var unavailable = languageVoiceUnavailable();
    ttsButtons.forEach(function (button) {
      button.hidden = false;
      button.classList.remove("is-speaking");
      button.setAttribute("aria-pressed", "false");
      button.disabled = unavailable;
      var icon = button.querySelector("i");
      if (unavailable) {
        button.title = dict.ttsUnavailable;
        button.setAttribute("aria-label", dict.ttsUnavailable);
        if (icon) icon.className = "bi bi-volume-mute";
      } else {
        var name = button.getAttribute("data-tts-name") || "text";
        button.title = dict.ttsListen;
        button.setAttribute("aria-label", dict.ttsListenTo + " " + name);
        if (icon) icon.className = "bi bi-volume-up";
      }
    });
    var note = document.getElementById("languageTtsNote");
    if (note) {
      if (unavailable) {
        note.textContent = dict.ttsUnavailable;
        note.hidden = false;
      } else {
        note.textContent = "";
        note.hidden = true;
      }
    }
  }

  function stopTts() {
    var previous = activeTtsButton;
    activeTtsButton = null;
    if (ttsSupported && (window.speechSynthesis.speaking || window.speechSynthesis.pending)) {
      window.speechSynthesis.cancel();
    }
    if (previous) setTtsButtonState(previous, false);
  }

  function applyLanguage(langCode) {
    currentLanguage = (I18N[langCode] || TEXT_LANG_ALIAS[langCode]) ? langCode : "en";
    var dict = currentDict();
    document.querySelectorAll("[data-i18n]").forEach(function (el) {
      var key = el.getAttribute("data-i18n");
      if (Object.prototype.hasOwnProperty.call(dict, key)) el.textContent = dict[key];
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach(function (el) {
      var key = el.getAttribute("data-i18n-placeholder");
      if (Object.prototype.hasOwnProperty.call(dict, key)) el.setAttribute("placeholder", dict[key]);
    });
    document.querySelectorAll("[data-i18n-title]").forEach(function (el) {
      var key = el.getAttribute("data-i18n-title");
      if (Object.prototype.hasOwnProperty.call(dict, key)) el.setAttribute("title", dict[key]);
    });
    var bar = document.querySelector(".language-bar");
    var pageTitleKey = bar ? bar.getAttribute("data-page-title") : "";
    if (pageTitleKey && Object.prototype.hasOwnProperty.call(dict, pageTitleKey)) {
      document.title = dict[pageTitleKey];
    }
    document.documentElement.lang = HTML_LANG[currentLanguage] || "en";
    updateTtsForLanguage();
  }

  if (ttsButtons.length && ttsSupported) {
    ttsButtons.forEach(function (button) {
      button.addEventListener("click", function () {
        if (button.disabled) return;
        if (activeTtsButton === button) {
          stopTts();
          return;
        }
        stopTts();
        var target = document.getElementById(button.getAttribute("data-tts-target"));
        var text = target ? (target.textContent || "").replace(/\s+/g, " ").trim() : "";
        if (!text) return;
        var config = TTS_LANG_CONFIG[currentLanguage] || TTS_LANG_CONFIG.en;
        var voice = pickVoiceForLanguage(currentLanguage);
        var utterance = new SpeechSynthesisUtterance(text);
        if (voice) {
          utterance.voice = voice;
          utterance.lang = voice.lang || config.lang;
        } else {
          utterance.lang = config.lang;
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
            showToast(currentDict().ttsUnavailable || "Text-to-speech is unavailable on this device.", "danger");
          }
        };
        activeTtsButton = button;
        setTtsButtonState(button, true);
        window.speechSynthesis.speak(utterance);
      });
    });

    if (typeof window.speechSynthesis.addEventListener === "function") {
      window.speechSynthesis.addEventListener("voiceschanged", updateTtsForLanguage);
    }
    window.addEventListener("pagehide", stopTts);
  }

  if (languageSelect) {
    var savedLanguage = "";
    try {
      savedLanguage = window.localStorage.getItem("elderconnectLanguage") || "";
    } catch (err) {
      savedLanguage = "";
    }
    if (savedLanguage && (I18N[savedLanguage] || TEXT_LANG_ALIAS[savedLanguage])) {
      currentLanguage = savedLanguage;
    }
    languageSelect.value = currentLanguage;
    languageSelect.addEventListener("change", function () {
      stopTts();
      applyLanguage(languageSelect.value);
      try {
        window.localStorage.setItem("elderconnectLanguage", languageSelect.value);
      } catch (err) {
        // Storage can be unavailable in private or restricted browsing.
      }
    });
    applyLanguage(currentLanguage);
  } else {
    updateTtsForLanguage();
  }
})();
