// Cover letters for the job board.
// The letter templates are loaded from a file on your own computer and kept
// in this browser's storage only. They are never uploaded or put in the repo.
(() => {
  const KEY = "coverLetters";
  const $ = s => document.querySelector(s);
  let FOCUS = {};
  fetch("company_focus.json").then(r => r.json()).then(d => FOCUS = d).catch(() => {});

  const load = () => { try { return JSON.parse(localStorage.getItem(KEY)); } catch { return null; } };
  const save = v => localStorage.setItem(KEY, JSON.stringify(v));

  // ---------- pick a letter and fill in the blanks
  function pickVariant(job, letters) {
    const v = letters.variants;
    if (job.type === "Research" && v.Research) return "Research";
    const d = job.disciplines || [];
    if (!d.includes("Aerospace") && d.includes("Mechanical") && !job.aero_company && v.Mechanical) return "Mechanical";
    if (d.includes("Research") && !d.includes("Aerospace") && /lab|universit|institut/i.test(job.company) && v.Research) return "Research";
    return v.Aerospace ? "Aerospace" : Object.keys(v)[0];
  }
  const cleanTitle = t => t.replace(/\s*[-–|,(]\s*(summer|fall|spring|winter)\s*20\d\d.*$/i, "").replace(/\s+/g, " ").trim();
  function workType(job) {
    const t = job.title.toLowerCase();
    for (const [rx, s] of [[/thermal|heat/, "thermal systems"], [/structur|stress|loads/, "structural design and analysis"],
      [/propulsion|engine|combustion|rocket/, "propulsion"], [/test/, "test engineering"], [/manufactur|production/, "manufacturing engineering"],
      [/design/, "mechanical design"], [/integration/, "hardware integration and test"], [/fluid|cfd|aero/, "fluid and aerodynamic analysis"],
      [/robot/, "robotic systems"], [/quality|reliab/, "quality and reliability engineering"]]) if (rx.test(t)) return s;
    return "hands-on engineering work like this role";
  }
  function fill(job, letters, variant) {
    const co = job.company.replace(/\s*\(.*\)$/, "");
    const focus = FOCUS[job.company] || FOCUS[co];
    const poss = co.endsWith("s") ? co + "’" : co + "’s";
    const why = {
      Aerospace: focus
        ? `Contributing to ${focus} at ${co} is a big part of why I am applying, and my wind tunnel testing and aircraft design work would carry directly into that work.`
        : `${poss} engineering work is the kind of challenge I want to build my career on, and this role would let me put my design and testing experience to use from day one.`,
      Mechanical: focus
        ? `I am excited by ${poss} work on ${focus}, and I would value the chance to help design and build the hardware behind it.`
        : `I am excited by the hardware ${co} builds, and I would value the chance to help design, make, and test it.`,
      Research: focus
        ? `Your work on ${focus} interests me, and I would welcome the chance to bring my experimental and computational background to it.`
        : `The research at ${co} interests me, and I would welcome the chance to bring my experimental and computational background to it.`,
    }[variant] || "";
    const map = [
      [/\[\[Hiring Manager[^\]]*\]\]/g, "Hiring Team"],
      [/\[\[Professor Last Name[^\]]*\]\]/g, "Hiring Committee"],
      [/\[\[Position Title\]\]/g, cleanTitle(job.title)],
      [/ in the \[\[Lab Name\]\] at /g, " at "],
      [/\[\[Lab Name\]\]/g, co],
      [/\[\[Institution or Organization\]\]/g, co],
      [/\[\[Company\]\]’s/g, poss],
      [/\[\[Company\]\]/g, co],
      [/\[\[program, aircraft, or team[^\]]*\]\]/g, focus || "engineering programs"],
      [/\[\[the type of work in the posting[^\]]*\]\]/g, workType(job)],
      [/\[\[research topic of the lab\]\]/g, focus || "engineering research"],
      [/\[\[One or two sentences on why[^\]]*\]\]/g, why],
    ];
    const paras = letters.variants[variant].map(p => map.reduce((s, [rx, v]) => s.replace(rx, v), p));
    return [letters.contact, "", new Date().toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" }), "",
      ...paras.flatMap(p => [p, ""]), "Best regards,", letters.name].join("\n");
  }

  // ---------- .docx writer (a .docx is a zip of a few XML files)
  const crcTable = Array.from({ length: 256 }, (_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; return c >>> 0; });
  const crc32 = b => { let c = 0xffffffff; for (const x of b) c = crcTable[(c ^ x) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };
  function zip(files) {
    const enc = new TextEncoder(), parts = [], central = []; let offset = 0;
    for (const [name, text] of files) {
      const n = enc.encode(name), data = enc.encode(text), crc = crc32(data);
      const h = new DataView(new ArrayBuffer(30));
      [[0, 0x04034b50, 4], [4, 20, 2], [8, 0, 2], [14, crc, 4], [18, data.length, 4], [22, data.length, 4], [26, n.length, 2]]
        .forEach(([o, v, s]) => s === 4 ? h.setUint32(o, v, true) : h.setUint16(o, v, true));
      const c = new DataView(new ArrayBuffer(46));
      [[0, 0x02014b50, 4], [4, 20, 2], [6, 20, 2], [16, crc, 4], [20, data.length, 4], [24, data.length, 4], [28, n.length, 2], [42, offset, 4]]
        .forEach(([o, v, s]) => s === 4 ? c.setUint32(o, v, true) : c.setUint16(o, v, true));
      parts.push(h, n, data); central.push(c, n); offset += 30 + n.length + data.length;
    }
    const size = central.reduce((s, x) => s + x.byteLength, 0), e = new DataView(new ArrayBuffer(22));
    [[0, 0x06054b50, 4], [8, files.length, 2], [10, files.length, 2], [12, size, 4], [16, offset, 4]]
      .forEach(([o, v, s]) => s === 4 ? e.setUint32(o, v, true) : e.setUint16(o, v, true));
    return new Blob([...parts, ...central, e], { type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" });
  }
  const x = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  function docx(text) {
    const run = t => `<w:r><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman"/><w:sz w:val="24"/></w:rPr><w:t xml:space="preserve">${x(t)}</w:t></w:r>`;
    const body = text.split("\n").map(l => `<w:p><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>${l ? run(l) : ""}</w:p>`).join("");
    const W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"';
    return zip([
      ["[Content_Types].xml", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>`],
      ["_rels/.rels", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>`],
      ["word/document.xml", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document ${W}><w:body>${body}<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr></w:body></w:document>`],
    ]);
  }
  const fileName = job => `Cover Letter - ${job.company.replace(/\s*\(.*\)$/, "")} - ${cleanTitle(job.title)}`.replace(/[\\/:*?"<>|]/g, "").slice(0, 120) + ".docx";

  // ---------- dialog
  const dlg = document.createElement("dialog");
  dlg.id = "letterDlg";
  dlg.innerHTML = `<form method="dialog" class="lt">
    <h3 id="ltHead">Cover letter</h3>
    <div id="ltSetup" hidden>
      <p>Load your cover letter file (<b>my-cover-letters.json</b>) once. It is saved in this browser only and never uploaded or put on GitHub.</p>
      <input type="file" id="ltFile" accept=".json,application/json">
      <p class="meta" id="ltErr"></p>
    </div>
    <div id="ltBody" hidden>
      <div class="bar"><label>Version <select id="ltVar"></select></label>
        <span class="meta">Read it over and edit anything below before downloading.</span></div>
      <textarea id="ltText" rows="22"></textarea>
      <div class="bar" style="margin-top:10px">
        <button type="button" class="btn" id="ltDl"><b>Download Word file</b></button>
        <button type="button" class="btn" id="ltCopy">Copy text</button>
        <span class="meta" id="ltMsg"></span>
      </div>
    </div>
    <div class="bar" style="justify-content:space-between;margin-top:8px">
      <button type="button" class="btn" id="ltForget" hidden>Remove my letters from this browser</button>
      <button class="btn" value="close">Close</button>
    </div></form>`;
  document.body.append(dlg);
  const st = document.createElement("style");
  st.textContent = `#letterDlg{border:1px solid var(--line);border-radius:12px;background:var(--card);color:var(--ink);width:min(820px,96vw);padding:18px}
    #letterDlg::backdrop{background:rgba(0,0,0,.45)} #letterDlg h3{margin:0 0 10px;font-size:17px}
    #ltText{width:100%;font:15px/1.5 "Times New Roman",serif;padding:12px}`;
  document.head.append(st);

  let current = null;
  function show(job) {
    current = job;
    const letters = load();
    $("#ltHead").textContent = job ? `Cover letter: ${cleanTitle(job.title)} at ${job.company}` : "Your cover letters";
    $("#ltSetup").hidden = !!letters;
    $("#ltBody").hidden = !(letters && job);
    $("#ltForget").hidden = !letters;
    $("#ltMsg").textContent = "";
    if (letters && job) {
      const v = pickVariant(job, letters);
      $("#ltVar").innerHTML = Object.keys(letters.variants).map(k => `<option ${k === v ? "selected" : ""}>${x(k)}</option>`).join("");
      $("#ltText").value = fill(job, letters, v);
    }
    if (!dlg.open) dlg.showModal();
  }
  $("#ltVar").onchange = () => { $("#ltText").value = fill(current, load(), $("#ltVar").value); };
  $("#ltFile").onchange = async e => {
    try {
      const d = JSON.parse(await e.target.files[0].text());
      if (!d.variants || !Object.keys(d.variants).length) throw new Error();
      save(d); $("#ltErr").textContent = ""; show(current);
    } catch { $("#ltErr").textContent = "That file doesn't look like a cover letter file."; }
    e.target.value = "";
  };
  $("#ltDl").onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(docx($("#ltText").value));
    a.download = fileName(current); a.click();
    $("#ltMsg").textContent = "Downloaded " + a.download;
  };
  $("#ltCopy").onclick = async () => {
    try { await navigator.clipboard.writeText($("#ltText").value); $("#ltMsg").textContent = "Copied."; }
    catch { $("#ltMsg").textContent = "Copy didn't work here; select the text and press Ctrl+C."; }
  };
  $("#ltForget").onclick = () => { localStorage.removeItem(KEY); show(current); };

  window.CoverLetters = { show, hasLetters: () => !!load() };
})();
