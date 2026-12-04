function setSplitMode(mode) {
  const modeInput = document.getElementById('split-mode-input');
  const equalPanel = document.getElementById('equal-split-panel');
  const manualPanel = document.getElementById('manual-split-panel');
  const btnEqual = document.getElementById('btn-mode-equal');
  const btnManual = document.getElementById('btn-mode-manual');
  if (!modeInput || !equalPanel || !manualPanel) return;

  modeInput.value = mode;
  const active = 'px-2.5 py-1 rounded-md font-medium bg-white text-slate-900 shadow-sm transition cursor-pointer';
  const inactive = 'px-2.5 py-1 rounded-md font-medium text-slate-600 hover:text-slate-900 transition cursor-pointer';

  if (mode === 'manual') {
    equalPanel.classList.add('hidden');
    manualPanel.classList.remove('hidden');
    btnManual.className = active;
    btnEqual.className = inactive;
    updateManualRemaining();
  } else {
    manualPanel.classList.add('hidden');
    equalPanel.classList.remove('hidden');
    btnEqual.className = active;
    btnManual.className = inactive;
  }
}

function getManualSplitState() {
  const amountInput = document.getElementById('expense-amount');
  const totalVal = parseFloat(amountInput?.value || '0');
  const totalPaise = Number.isFinite(totalVal) ? Math.round(totalVal * 100) : 0;

  let assignedPaise = 0;
  document.querySelectorAll('.manual-share-input').forEach((inp) => {
    const v = parseFloat(inp.value || '0');
    if (Number.isFinite(v) && v > 0) assignedPaise += Math.round(v * 100);
  });

  return { totalPaise, assignedPaise, diff: totalPaise - assignedPaise };
}

function updateManualRemaining() {
  const badge = document.getElementById('manual-remaining-badge');
  if (!badge) return;

  const { totalPaise, diff } = getManualSplitState();

  if (totalPaise <= 0) {
    badge.textContent = 'Enter total amount';
    badge.className = 'font-medium text-slate-500';
    return;
  }

  const fmt = (p) => `₹${Math.floor(Math.abs(p) / 100)}.${String(Math.abs(p) % 100).padStart(2, '0')}`;
  if (diff === 0) {
    badge.textContent = 'Matched ✓';
    badge.className = 'font-semibold text-emerald-600';
  } else if (diff > 0) {
    badge.textContent = `${fmt(diff)} left to assign`;
    badge.className = 'font-medium text-amber-600';
  } else {
    badge.textContent = `Over by ${fmt(diff)}`;
    badge.className = 'font-semibold text-rose-600';
  }
}

function initSpendingChart() {
  const canvas = document.getElementById('spending-chart');
  if (!canvas || typeof Chart === 'undefined') return;

  const labels = JSON.parse(canvas.dataset.labels || '[]');
  const valuesPaise = JSON.parse(canvas.dataset.values || '[]');
  const totalPaise = valuesPaise.reduce((a, b) => a + b, 0);

  new Chart(canvas, {
    type: 'doughnut',
    data: {
      labels,
      datasets: [{
        data: valuesPaise,
        backgroundColor: [
          '#0b3b8c', '#00baf2', '#00a86b', '#5f259f',
          '#f59e0b', '#2563eb', '#14b8a6', '#e11d48',
        ],
        borderWidth: 2,
        borderColor: '#ffffff',
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: '62%',
      plugins: {
        legend: {
          position: window.innerWidth < 640 ? 'bottom' : 'right',
          labels: { boxWidth: 12, padding: 12, font: { size: 12 } },
        },
        tooltip: {
          callbacks: {
            label: (ctx) => {
              const p = ctx.raw || 0;
              const rupees = `₹${Math.floor(p / 100)}.${String(p % 100).padStart(2, '0')}`;
              const pct = totalPaise > 0 ? ((p / totalPaise) * 100).toFixed(1) : '0.0';
              return ` ${ctx.label}: ${rupees} (${pct}%)`;
            },
          },
        },
      },
    },
  });
}

document.addEventListener('DOMContentLoaded', () => {
  // Confirm reset form
  const resetForm = document.getElementById('reset-form');
  if (resetForm) {
    resetForm.addEventListener('submit', (e) => {
      if (!confirm('Reset all members and expenses?')) e.preventDefault();
    });
  }

  // Split mode toggle
  document.getElementById('btn-mode-equal')?.addEventListener('click', () => setSplitMode('equal'));
  document.getElementById('btn-mode-manual')?.addEventListener('click', () => setSplitMode('manual'));

  // Select All / None checkboxes
  document.getElementById('btn-split-all')?.addEventListener('click', () => {
    document.querySelectorAll('.split-checkbox').forEach((cb) => { cb.checked = true; });
  });
  document.getElementById('btn-split-none')?.addEventListener('click', () => {
    document.querySelectorAll('.split-checkbox').forEach((cb) => { cb.checked = false; });
  });

  // Live manual split validation & submit guard
  document.getElementById('expense-amount')?.addEventListener('input', updateManualRemaining);
  document.querySelectorAll('.manual-share-input').forEach((inp) => {
    inp.addEventListener('input', updateManualRemaining);
  });
  document.getElementById('expense-form')?.addEventListener('submit', (e) => {
    if (document.getElementById('split-mode-input')?.value !== 'manual') return;
    const { totalPaise, diff } = getManualSplitState();
    if (totalPaise <= 0 || diff !== 0) {
      e.preventDefault();
      updateManualRemaining();
      document.querySelector('.manual-share-input')?.focus();
    }
  });

  // Copy UPI link buttons
  document.querySelectorAll('.copy-upi-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const link = btn.getAttribute('data-upi');
      if (!link) return;
      navigator.clipboard.writeText(link).then(() => {
        const original = btn.textContent;
        btn.textContent = 'Copied!';
        setTimeout(() => { btn.textContent = original; }, 1500);
      });
    });
  });

  initSpendingChart();
});
