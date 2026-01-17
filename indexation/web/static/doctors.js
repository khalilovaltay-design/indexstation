function rid() {
  if (window.crypto && crypto.randomUUID) return "tmp_" + crypto.randomUUID();
  return "tmp_" + Math.random().toString(16).slice(2) + Date.now();
}

const alertBox = document.getElementById("alertBox");
const findInput = document.getElementById("findInput");

function setAlert(lines) {
  alertBox.textContent = (lines && lines.length) ? lines.join("\n") : "";
}

let duplicateRidSet = new Set();

function computeDuplicates(data) {
  const alerts = [];
  duplicateRidSet = new Set();

  const seenId = new Map(); // id_display -> rid
  const seenCombo = new Map(); // doctor|object|city -> rid

  for (const row of data) {
    const _rid = row._rid;

    const idd = (row.id_display || "").trim();
    if (idd) {
      if (seenId.has(idd)) {
        duplicateRidSet.add(_rid);
        duplicateRidSet.add(seenId.get(idd));
        alerts.push(`Duplicate ID (display): ${idd}`);
      } else {
        seenId.set(idd, _rid);
      }
    }

    const doctor = (row.doctor || "").trim();
    const object = (row.object || "").trim();
    const city = (row.city || "").trim();

    if (doctor && object && city) {
      const key = `${doctor}|${object}|${city}`.toLowerCase();
      if (seenCombo.has(key)) {
        duplicateRidSet.add(_rid);
        duplicateRidSet.add(seenCombo.get(key));
        alerts.push(`Duplicate Doctor/Object/City: (${doctor}, ${object}, ${city})`);
      } else {
        seenCombo.set(key, _rid);
      }
    }
  }

  // unique alerts
  setAlert([...new Set(alerts)]);
}

const table = new Tabulator("#table", {
  layout: "fitColumns",
  height: "70vh",
  selectable: true,
  index: "_rid",
  reactiveData: true,
  rowFormatter: function(row){
    const d = row.getData();
    if (duplicateRidSet.has(d._rid)) {
      row.getElement().style.backgroundColor = "#5b1a1a";
    } else {
      row.getElement().style.backgroundColor = "";
    }
  },
  columns: [
    {title:"ID", field:"id_display", width:120, editor:false},
    {title:"Doctor", field:"doctor", editor:"input"},
    {title:"Object", field:"object", editor:"input"},
    {title:"Spec", field:"spec", editor:"input"},
    {title:"Kat", field:"kat", editor:"input"},
    {title:"City", field:"city", editor:"input"},
    {title:"Region", field:"region", editor:"input"},
    {title:"Coefficient", field:"coefficient", editor:"input"},
    {title:"Tel", field:"tel", editor:"input"},
    {title:"Birthday", field:"birthday", editor:"input"},
    {title:"Status", field:"status", editor:"input"},
  ],
  dataChanged: function(data){
    computeDuplicates(data);
    table.redraw(true);
  }
});

async function loadDoctors() {
  const res = await fetch("/api/doctors");
  const js = await res.json();
  const rows = (js.rows || []).map(r => ({...r, _rid: r.id_full || rid()}));
  await table.setData(rows);
  computeDuplicates(table.getData());
  table.redraw(true);
}

document.getElementById("btnAdd").addEventListener("click", () => {
  table.addRow({
    _rid: rid(),
    id_full: "",
    id_display: "",
    doctor: "",
    object: "",
    spec: "",
    kat: "",
    city: "",
    region: "",
    coefficient: "1.0",
    tel: "",
    birthday: "",
    status: "active",
  }, true);
});

document.getElementById("btnDelete").addEventListener("click", async () => {
  const rows = table.getSelectedData();
  if (!rows.length) return;

  if (!confirm("Delete selected rows?")) return;

  // delete saved rows from DB; unsaved rows only removed from UI
  const ids = rows.map(r => (r.id_full || "").trim()).filter(Boolean);

  if (ids.length) {
    const res = await fetch("/api/doctors/delete", {
      method: "POST",
      headers: {"Content-Type":"application/json"},
      body: JSON.stringify({ids})
    });
    const js = await res.json();
    if (!res.ok) {
      alert(js.error || "Delete error");
      return;
    }
  }

  // remove from table UI
  for (const r of rows) table.deleteRow(r._rid);
});

document.getElementById("btnClear").addEventListener("click", async () => {
  if (!confirm("Clear ALL doctors and restart codes from 0?")) return;

  const res = await fetch("/api/doctors/clear_all", {method:"POST"});
  const js = await res.json();
  if (!res.ok) {
    alert(js.error || "Clear error");
    return;
  }
  await table.setData([]);
  setAlert([]);
});

document.getElementById("btnSave").addEventListener("click", async () => {
  const data = table.getData().map(r => ({
    id_full: r.id_full || "",
    doctor: r.doctor || "",
    object: r.object || "",
    spec: r.spec || "",
    kat: r.kat || "",
    city: r.city || "",
    region: r.region || "",
    coefficient: r.coefficient || "1.0",
    tel: r.tel || "",
    birthday: r.birthday || "",
    status: r.status || "active",
  }));

  const res = await fetch("/api/doctors/save", {
    method:"POST",
    headers: {"Content-Type":"application/json"},
    body: JSON.stringify({rows: data})
  });

  const js = await res.json();
  if (!res.ok) {
    alert(js.error || "Save error");
    return;
  }

  if (js.warnings && js.warnings.length) {
    alert("SAVE warnings:\n\n" + js.warnings.join("\n"));
  }

  const rows = (js.rows || []).map(r => ({...r, _rid: r.id_full || rid()}));
  await table.setData(rows);
  computeDuplicates(table.getData());
  table.redraw(true);
});

document.getElementById("btnExport").addEventListener("click", () => {
  window.open("/api/doctors/export", "_blank");
});

document.getElementById("fileInput").addEventListener("change", async (e) => {
  const f = e.target.files && e.target.files[0];
  if (!f) return;

  const fd = new FormData();
  fd.append("file", f);

  const res = await fetch("/api/doctors/import_preview", {method:"POST", body: fd});
  const js = await res.json();

  if (!res.ok) {
    alert(js.error || "Import error");
    e.target.value = "";
    return;
  }

  const imported = js.rows || [];
  for (const r of imported) {
    table.addRow({...r, _rid: rid(), id_full:"", id_display:""}, false);
  }

  computeDuplicates(table.getData());
  table.redraw(true);

  alert(`Imported to table: ${js.imported}\n(IDs were NOT generated. Press SAVE to generate IDs + write DB.)`);
  e.target.value = "";
});

// FIND (global filter)
findInput.addEventListener("input", () => {
  const t = (findInput.value || "").toLowerCase().trim();
  if (!t) {
    table.clearFilter(true);
    return;
  }

  table.setFilter((rowData) => {
    return Object.values(rowData).some(v => String(v || "").toLowerCase().includes(t));
  });
});

loadDoctors();
