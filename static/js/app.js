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
    if (score >= 8) return { label: "Very urgent", bar: "bg-danger", text: "text-danger" };
    if (score >= 4) return { label: "Urgent", bar: "bg-warning", text: "text-warning" };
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
      submitLabel.textContent = isLoading ? "Analysing report…" : "Analyse report";
    }

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      clearAlert();
      if (!form.checkValidity()) {
        form.reportValidity();
        return;
      }
      setLoading(true);
      fetch(form.getAttribute("action") || "/submit_report", {
        method: "POST",
        body: new FormData(form),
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

  document.addEventListener("click", function (event) {
    var btn = event.target.closest("[data-status-action]");
    if (!btn) return;
    var reportId = btn.getAttribute("data-report-id");
    var status = btn.getAttribute("data-status");
    btn.disabled = true;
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
        btn.disabled = false;
      });
  });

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
          box.classList.remove("alert-light");
          box.classList.add(payload.ok ? "alert-success" : "alert-warning");
          box.textContent = payload.message || (payload.ok ? "Connection OK." : "Connection failed.");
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
})();
