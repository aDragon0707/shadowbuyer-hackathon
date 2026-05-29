const path = require("path");
const pptxgen = require("pptxgenjs");

const out = path.resolve(__dirname, "..", "demo", "ShadowBuyer_Hackathon_Deck.pptx");

const pptx = new pptxgen();
pptx.layout = "LAYOUT_WIDE";
pptx.author = "ShadowBuyer";
pptx.subject = "Bright Data Web Data UNLOCKED Hackathon";
pptx.title = "ShadowBuyer Hackathon Deck";
pptx.company = "ShadowBuyer";
pptx.lang = "en-US";
pptx.theme = {
  headFontFace: "Aptos Display",
  bodyFontFace: "Aptos",
  lang: "en-US",
};
pptx.defineLayout({ name: "LAYOUT_WIDE", width: 13.333, height: 7.5 });

const C = {
  ink: "24313D",
  muted: "647184",
  paper: "F4F7F8",
  panel: "FCFDFD",
  line: "D5DDE3",
  blue: "2468B2",
  green: "16835F",
  amber: "B77A1E",
  red: "B24C35",
};

function addBg(slide) {
  slide.background = { color: C.paper };
  slide.addShape(pptx.ShapeType.rect, {
    x: 0,
    y: 0,
    w: 13.333,
    h: 7.5,
    fill: { color: C.paper },
    line: { color: C.paper },
  });
  for (let x = 0.3; x < 13.333; x += 0.8) {
    slide.addShape(pptx.ShapeType.line, {
      x,
      y: 0,
      w: 0,
      h: 7.5,
      line: { color: "E1E7EC", transparency: 40, width: 0.4 },
    });
  }
}

function footer(slide, n) {
  slide.addText("ShadowBuyer · Bright Data Web Data UNLOCKED", {
    x: 0.5,
    y: 7.05,
    w: 7,
    h: 0.25,
    fontFace: "Aptos",
    fontSize: 8,
    color: C.muted,
    margin: 0,
  });
  slide.addText(String(n), {
    x: 12.45,
    y: 7.05,
    w: 0.35,
    h: 0.25,
    align: "right",
    fontSize: 8,
    color: C.muted,
    margin: 0,
  });
}

function title(slide, text, sub) {
  slide.addText(text, {
    x: 0.65,
    y: 0.55,
    w: 8.7,
    h: 1.05,
    fontFace: "Aptos Display",
    fontSize: 34,
    bold: true,
    color: C.ink,
    margin: 0,
    breakLine: false,
    fit: "shrink",
  });
  if (sub) {
    slide.addText(sub, {
      x: 0.68,
      y: 1.55,
      w: 7.9,
      h: 0.48,
      fontSize: 13,
      color: C.muted,
      margin: 0,
      fit: "shrink",
    });
  }
}

function chip(slide, text, x, y, color = C.blue) {
  slide.addShape(pptx.ShapeType.roundRect, {
    x,
    y,
    w: 2.25,
    h: 0.38,
    rectRadius: 0.04,
    fill: { color: "FFFFFF", transparency: 0 },
    line: { color: C.line, width: 1 },
  });
  slide.addText(text, {
    x: x + 0.11,
    y: y + 0.09,
    w: 2.03,
    h: 0.16,
    fontSize: 8.5,
    bold: true,
    color,
    align: "center",
    margin: 0,
  });
}

function card(slide, x, y, w, h, heading, body, color = C.blue) {
  slide.addShape(pptx.ShapeType.roundRect, {
    x,
    y,
    w,
    h,
    rectRadius: 0.04,
    fill: { color: C.panel },
    line: { color: C.line, width: 1 },
    shadow: { type: "outer", opacity: 0.08, blur: 2, angle: 45, distance: 1 },
  });
  slide.addShape(pptx.ShapeType.rect, {
    x,
    y,
    w,
    h: 0.1,
    fill: { color },
    line: { color },
  });
  slide.addText(heading, {
    x: x + 0.18,
    y: y + 0.26,
    w: w - 0.36,
    h: 0.36,
    fontSize: 15,
    bold: true,
    color: C.ink,
    margin: 0,
  });
  slide.addText(body, {
    x: x + 0.18,
    y: y + 0.78,
    w: w - 0.36,
    h: h - 0.95,
    fontSize: 10.5,
    color: C.muted,
    margin: 0,
    breakLine: false,
    fit: "shrink",
    valign: "mid",
  });
}

function slide1() {
  const s = pptx.addSlide();
  addBg(s);
  s.addText("ShadowBuyer", {
    x: 0.7,
    y: 0.65,
    w: 6.2,
    h: 0.55,
    fontSize: 18,
    bold: true,
    color: C.blue,
    margin: 0,
  });
  s.addText("Live web data is not evidence.", {
    x: 0.68,
    y: 1.35,
    w: 8.2,
    h: 1.45,
    fontFace: "Aptos Display",
    fontSize: 48,
    bold: true,
    color: C.ink,
    margin: 0,
    fit: "shrink",
  });
  s.addText("Bright Data-powered audit agent for hotel pricing and fee-transparency evidence.", {
    x: 0.72,
    y: 3.05,
    w: 6.7,
    h: 0.72,
    fontSize: 17,
    color: C.muted,
    margin: 0,
    fit: "shrink",
  });
  chip(s, "UNLOCKED - AGENT", 0.72, 4.1, C.blue);
  chip(s, "INTELLIGENCE", 3.12, 4.1, C.green);
  chip(s, "INFRASTRUCTURE", 5.52, 4.1, C.amber);

  card(s, 8.35, 1.05, 3.9, 4.7, "From row to evidence package", "Public hotel page\n→ Bright Data route\n→ rendered screenshot\n→ hashes + manifest\n→ bounded report", C.blue);
  footer(s, 1);
}

function slide2() {
  const s = pptx.addSlide();
  addBg(s);
  title(s, "ShadowBuyer is a 1-3-1 audit agent.", "Coordinator controls the experiment. Workers collect evidence. Reviewers bound the claim.");
  card(s, 0.8, 2.45, 3.2, 2.35, "Coordinator", "Experiment id, country targets, sampling window, canonical fingerprint, and dispatch-only jitter.", C.blue);
  s.addText("→", { x: 4.25, y: 3.2, w: 0.4, h: 0.4, fontSize: 26, bold: true, color: C.blue, margin: 0 });
  card(s, 4.85, 2.45, 3.2, 2.35, "Bright Data Workers", "Fetch through Web Unlocker or proxy path, render pages, persist HTML and screenshot evidence.", C.green);
  s.addText("→", { x: 8.3, y: 3.2, w: 0.4, h: 0.4, fontSize: 26, bold: true, color: C.blue, margin: 0 });
  card(s, 8.9, 2.45, 3.2, 2.35, "Reviewer Layer", "Extract same-offer fields, run statistical checks, preserve failures, write claim-bounded report.", C.amber);
  footer(s, 2);
}

function slide3() {
  const s = pptx.addSlide();
  addBg(s);
  title(s, "Bright Data makes the geography credible.", "The product depends on controlled public-web access, not only parsing.");
  card(s, 0.75, 2.15, 3.4, 2.2, "Web Unlocker REST", "Active unblocker zone, bearer API key, raw response capture, and smoke-test path.", C.blue);
  card(s, 4.55, 2.15, 3.4, 2.2, "Geo preflight", "Exit-country check before Booking capture. Mismatches cannot become clean evidence.", C.green);
  card(s, 8.35, 2.15, 3.4, 2.2, "Proxy-ready design", "SuperProxy credentials can add country and ZIP targeting without changing the evidence contract.", C.amber);
  s.addText("First live run stays intentionally small: US-only smoke before multi-country capture.", {
    x: 1.05,
    y: 5.18,
    w: 10.8,
    h: 0.45,
    fontSize: 15,
    bold: true,
    color: C.ink,
    align: "center",
    margin: 0,
  });
  footer(s, 3);
}

function slide4() {
  const s = pptx.addSlide();
  addBg(s);
  title(s, "The output is replayable evidence.", "Replay lets reviewers inspect what was captured after the live web changes.");
  card(s, 0.75, 2.1, 3.1, 3.3, "Artifact chain", "HTML SHA-256\nScreenshot SHA-256\nTarget crop SHA-256\nAppend-only audit JSONL\nManifest + report", C.blue);
  card(s, 4.1, 2.1, 3.1, 3.3, "Replay proof", "20 / 20 clean captures\nSG and US country views\n20 target-block crops\n20 observations", C.green);
  card(s, 7.45, 2.1, 4.2, 3.3, "Review boundary", "Primary p-value: 1.593791168806624e-05\nCondition gate blocked on taxes/fees inclusion/exclusion.\nNo legal or platform-wide claim.", C.amber);
  footer(s, 4);
}

function slide5() {
  const s = pptx.addSlide();
  addBg(s);
  title(s, "One evidence chain, two immediate users.", "Hotels need partner evidence. Transparency reviewers need conservative public-page methodology.");
  card(s, 0.9, 2.15, 5.15, 2.9, "Hotel revenue teams", "Audit OTA display parity, taxes, fees, currency presentation, room conditions, and partner escalation evidence.", C.blue);
  card(s, 6.55, 2.15, 5.15, 2.9, "Regulators and policy teams", "Inspect fee-transparency patterns with screenshots, sample status, methodology notes, and no legal overclaim.", C.green);
  s.addText("Monitoring-ready, not monitoring-heavy: each audit package can become a future scheduled checkpoint.", {
    x: 1.2,
    y: 5.55,
    w: 10.5,
    h: 0.42,
    fontSize: 14.5,
    bold: true,
    color: C.ink,
    align: "center",
    margin: 0,
  });
  footer(s, 5);
}

function slide6() {
  const s = pptx.addSlide();
  addBg(s);
  title(s, "Demo path: live smoke plus replayable proof.", "The submission focuses on credible evidence, not a broad dashboard.");
  card(s, 0.75, 2.0, 2.7, 2.25, "Verified", "95 tests passing\ncompileall passing\nreplay command ready", C.green);
  card(s, 3.75, 2.0, 2.7, 2.25, "Live proof", "Bright Data API key received\nactive zone configured\nUS smoke is first", C.blue);
  card(s, 6.75, 2.0, 2.7, 2.25, "Submission", "demo/index.html\ncover image\n6-slide deck\nvideo script", C.amber);
  card(s, 9.75, 2.0, 2.7, 2.25, "Boundary", "bounded transparency evidence\nnot legal discrimination\nnot platform-wide", C.red);
  s.addText("Next: publish repository, host demo page, record the 2-3 minute walkthrough.", {
    x: 1.0,
    y: 5.25,
    w: 11.2,
    h: 0.6,
    fontSize: 18,
    bold: true,
    color: C.ink,
    align: "center",
    margin: 0,
  });
  footer(s, 6);
}

[slide1, slide2, slide3, slide4, slide5, slide6].forEach((fn) => fn());

pptx.writeFile({ fileName: out });
