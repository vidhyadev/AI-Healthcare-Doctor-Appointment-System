/**
 * CarePulse Hospital — Frontend Interactivity & Validation
 */
document.addEventListener("DOMContentLoaded", () => {
  // 1. Enable Bootstrap 5 client-side validation feedback
  const forms = document.querySelectorAll(".needs-validation");
  forms.forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (!form.checkValidity()) {
        event.preventDefault();
        event.stopPropagation();
      }
      form.classList.add("was-validated");
    });
  });

  // 2. Disease Prediction Page: Symptom Counter, Validation & Clear Button
  const predictForm = document.getElementById("predictForm");
  const symptomCheckboxes = document.querySelectorAll(".symptom-checkbox");
  const selectedCountLabel = document.getElementById("selectedCountLabel");
  const symptomError = document.getElementById("symptomError");
  const clearSymptomsBtn = document.getElementById("clearSymptomsBtn");

  function updateSymptomCount() {
    if (!selectedCountLabel) return;
    const count = document.querySelectorAll(".symptom-checkbox:checked").length;
    selectedCountLabel.textContent = `${count} selected`;
    if (count > 0 && symptomError) {
      symptomError.classList.add("d-none");
    }
  }

  if (symptomCheckboxes.length > 0) {
    updateSymptomCount();
    symptomCheckboxes.forEach((cb) => cb.addEventListener("change", updateSymptomCount));
  }

  if (clearSymptomsBtn) {
    clearSymptomsBtn.addEventListener("click", () => {
      symptomCheckboxes.forEach((cb) => {
        cb.checked = false;
      });
      updateSymptomCount();
    });
  }

  if (predictForm) {
    predictForm.addEventListener("submit", (event) => {
      const checkedCount = document.querySelectorAll(".symptom-checkbox:checked").length;
      if (checkedCount === 0) {
        event.preventDefault();
        event.stopPropagation();
        if (symptomError) {
          symptomError.classList.remove("d-none");
        }
      }
    });
  }

  // 3. Appointment Page: Department -> Doctor Filtering & Live Booked-Slot Check
  const departmentSelect = document.getElementById("departmentSelect");
  const doctorSelect = document.getElementById("doctorSelect");
  const appointmentDateInput = document.getElementById("appointmentDate");
  const timeSlotSelect = document.getElementById("timeSlotSelect");
  const slotLoadingText = document.getElementById("slotLoadingText");
  const slotAvailabilityHint = document.getElementById("slotAvailabilityHint");

  const summaryEmpty = document.getElementById("doctorSummaryEmpty");
  const summaryFilled = document.getElementById("doctorSummaryFilled");
  const sumDocName = document.getElementById("sumDocName");
  const sumDocDept = document.getElementById("sumDocDept");
  const sumDocQual = document.getElementById("sumDocQual");
  const sumDocFee = document.getElementById("sumDocFee");
  const sumDocDays = document.getElementById("sumDocDays");

  // Store original doctor options so filtering never loses items
  const allDoctorOptions = doctorSelect
    ? Array.from(doctorSelect.querySelectorAll("option")).filter((opt) => opt.value !== "")
    : [];

  // Store original time slot labels
  const baseTimeSlots = timeSlotSelect
    ? Array.from(timeSlotSelect.querySelectorAll("option"))
        .filter((opt) => opt.value !== "")
        .map((opt) => opt.value)
    : [];

  function updateDoctorSummary() {
    if (!doctorSelect || !summaryEmpty || !summaryFilled) return;
    const selectedOpt = doctorSelect.options[doctorSelect.selectedIndex];
    if (!selectedOpt || !selectedOpt.value) {
      summaryEmpty.classList.remove("d-none");
      summaryFilled.classList.add("d-none");
      return;
    }

    summaryEmpty.classList.add("d-none");
    summaryFilled.classList.remove("d-none");

    sumDocName.textContent = selectedOpt.textContent.split(" (")[0];
    sumDocDept.textContent = selectedOpt.dataset.department || "";
    sumDocQual.textContent = selectedOpt.dataset.qualification || "";
    sumDocFee.textContent = `$${selectedOpt.dataset.fee || "0"}`;
    sumDocDays.textContent = selectedOpt.dataset.days || "";
  }

  function filterDoctorsByDepartment(preserveSelection = true) {
    if (!departmentSelect || !doctorSelect) return;
    const dept = departmentSelect.value.trim().toLowerCase();
    const previousDocId = doctorSelect.value;

    // Rebuild options safely
    doctorSelect.innerHTML = '<option value="">Choose a Doctor</option>';
    let matchedCount = 0;

    allDoctorOptions.forEach((opt) => {
      const optDept = (opt.dataset.department || "").trim().toLowerCase();
      if (!dept || optDept === dept) {
        const cloned = opt.cloneNode(true);
        if (preserveSelection && cloned.value === previousDocId) {
          cloned.selected = true;
        }
        doctorSelect.appendChild(cloned);
        matchedCount++;
      }
    });

    // If only one doctor in that department and none selected, auto-select it for convenience
    if (matchedCount === 1 && !doctorSelect.value) {
      doctorSelect.selectedIndex = 1;
    }

    updateDoctorSummary();
    refreshAvailableSlots();
  }

  async function refreshAvailableSlots() {
    if (!doctorSelect || !appointmentDateInput || !timeSlotSelect) return;
    const doctorId = doctorSelect.value;
    const chosenDate = appointmentDateInput.value;

    // Reset slot options
    const currentSlot = timeSlotSelect.value;
    timeSlotSelect.innerHTML = '<option value="">Choose a time slot</option>';
    baseTimeSlots.forEach((slot) => {
      const opt = document.createElement("option");
      opt.value = slot;
      opt.textContent = slot;
      if (slot === currentSlot) opt.selected = true;
      timeSlotSelect.appendChild(opt);
    });

    if (!doctorId || !chosenDate) {
      if (slotAvailabilityHint) {
        slotAvailabilityHint.textContent = "Select a doctor and date to view booked vs available slots.";
      }
      return;
    }

    if (slotLoadingText) slotLoadingText.classList.remove("d-none");
    try {
      const res = await fetch(`/api/booked-slots?doctor_id=${encodeURIComponent(doctorId)}&date=${encodeURIComponent(chosenDate)}`);
      const data = await res.json();
      const booked = new Set(data.booked_slots || []);

      Array.from(timeSlotSelect.options).forEach((opt) => {
        if (opt.value && booked.has(opt.value)) {
          opt.disabled = true;
          opt.textContent = `${opt.value} (Already Booked)`;
          if (opt.selected) {
            opt.selected = false;
            timeSlotSelect.value = "";
          }
        }
      });

      const availableCount = baseTimeSlots.length - booked.size;
      if (slotAvailabilityHint) {
        slotAvailabilityHint.textContent =
          availableCount > 0
            ? `${availableCount} of ${baseTimeSlots.length} time slots available on ${chosenDate}.`
            : `All slots are booked on ${chosenDate}. Please pick another date.`;
      }
    } catch (err) {
      console.error("Failed to check booked slots:", err);
    } finally {
      if (slotLoadingText) slotLoadingText.classList.add("d-none");
    }
  }

  if (departmentSelect && doctorSelect) {
    departmentSelect.addEventListener("change", () => filterDoctorsByDepartment(true));
    doctorSelect.addEventListener("change", () => {
      const selectedOpt = doctorSelect.options[doctorSelect.selectedIndex];
      if (selectedOpt && selectedOpt.dataset.department && !departmentSelect.value) {
        departmentSelect.value = selectedOpt.dataset.department;
      }
      updateDoctorSummary();
      refreshAvailableSlots();
    });
    if (appointmentDateInput) {
      appointmentDateInput.addEventListener("change", refreshAvailableSlots);
    }

    // Initialize state on load
    filterDoctorsByDepartment(true);
  }

  // 4. Login Page Helpers: Password Toggle & Demo Account Auto-Fill
  const toggleLoginPwd = document.getElementById("toggleLoginPwd");
  const loginPassword = document.getElementById("loginPassword");
  const loginEmail = document.getElementById("loginEmail");
  const fillDemoLogin = document.getElementById("fillDemoLogin");

  if (toggleLoginPwd && loginPassword) {
    toggleLoginPwd.addEventListener("click", () => {
      const isPwd = loginPassword.type === "password";
      loginPassword.type = isPwd ? "text" : "password";
      toggleLoginPwd.innerHTML = isPwd ? '<i class="bi bi-eye-slash"></i>' : '<i class="bi bi-eye"></i>';
    });
  }

  if (fillDemoLogin && loginEmail && loginPassword) {
    fillDemoLogin.addEventListener("click", () => {
      loginEmail.value = "patient@carepulse.com";
      loginPassword.value = "Patient@123";
    });
  }
});
