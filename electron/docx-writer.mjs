import { deflateRawSync, inflateRawSync } from "node:zlib";

const crcTable = Array.from({ length: 256 }, (_, index) => {
  let value = index;
  for (let bit = 0; bit < 8; bit += 1) {
    value = (value & 1) ? (0xedb88320 ^ (value >>> 1)) : (value >>> 1);
  }
  return value >>> 0;
});

function crc32(buffer) {
  let value = 0xffffffff;
  for (const byte of buffer) {
    value = crcTable[(value ^ byte) & 0xff] ^ (value >>> 8);
  }
  return (value ^ 0xffffffff) >>> 0;
}

function dosDateTime(date = new Date()) {
  const year = Math.max(1980, date.getFullYear());
  return {
    time: (date.getHours() << 11) | (date.getMinutes() << 5) | Math.floor(date.getSeconds() / 2),
    date: ((year - 1980) << 9) | ((date.getMonth() + 1) << 5) | date.getDate()
  };
}

function createZip(entries) {
  const localParts = [];
  const centralParts = [];
  let offset = 0;
  const timestamp = dosDateTime();

  for (const entry of entries) {
    const name = Buffer.from(entry.name, "utf8");
    const data = Buffer.isBuffer(entry.data) ? entry.data : Buffer.from(entry.data || "", "utf8");
    const compressed = deflateRawSync(data);
    const checksum = crc32(data);

    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4);
    local.writeUInt16LE(0x0800, 6);
    local.writeUInt16LE(8, 8);
    local.writeUInt16LE(timestamp.time, 10);
    local.writeUInt16LE(timestamp.date, 12);
    local.writeUInt32LE(checksum, 14);
    local.writeUInt32LE(compressed.length, 18);
    local.writeUInt32LE(data.length, 22);
    local.writeUInt16LE(name.length, 26);
    local.writeUInt16LE(0, 28);
    localParts.push(local, name, compressed);

    const central = Buffer.alloc(46);
    central.writeUInt32LE(0x02014b50, 0);
    central.writeUInt16LE(20, 4);
    central.writeUInt16LE(20, 6);
    central.writeUInt16LE(0x0800, 8);
    central.writeUInt16LE(8, 10);
    central.writeUInt16LE(timestamp.time, 12);
    central.writeUInt16LE(timestamp.date, 14);
    central.writeUInt32LE(checksum, 16);
    central.writeUInt32LE(compressed.length, 20);
    central.writeUInt32LE(data.length, 24);
    central.writeUInt16LE(name.length, 28);
    central.writeUInt16LE(0, 30);
    central.writeUInt16LE(0, 32);
    central.writeUInt16LE(0, 34);
    central.writeUInt16LE(0, 36);
    central.writeUInt32LE(0, 38);
    central.writeUInt32LE(offset, 42);
    centralParts.push(central, name);
    offset += local.length + name.length + compressed.length;
  }

  const centralDirectory = Buffer.concat(centralParts);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(0, 4);
  end.writeUInt16LE(0, 6);
  end.writeUInt16LE(entries.length, 8);
  end.writeUInt16LE(entries.length, 10);
  end.writeUInt32LE(centralDirectory.length, 12);
  end.writeUInt32LE(offset, 16);
  end.writeUInt16LE(0, 20);
  return Buffer.concat([...localParts, centralDirectory, end]);
}

export function createZipArchive(entries) {
  return createZip(entries);
}

function escapeXml(value) {
  return String(value || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

function paragraphXml(text, options = {}) {
  const clean = String(text || "")
    .replace(/^#{1,6}\s*/, "")
    .replace(/\*\*/g, "")
    .trim();
  if (!clean || clean === "---") {
    return "<w:p><w:pPr><w:spacing w:after=\"120\"/></w:pPr></w:p>";
  }
  const sectionHeading = /^(剧本信息|剧情简介：?|故事大纲|人物设定|正文|附录：.+)$/.test(clean);
  const scriptHeading = /^第\s*\d+\s*集/.test(clean)
    || /^\d+\s*[-－]\s*\d+/.test(clean)
    || /^人物\s*[:：]/.test(clean);
  const costumeChange = /^△.*换装/.test(clean);
  const bold = sectionHeading || scriptHeading;
  const title = Boolean(options.title);
  return [
    "<w:p>",
    "<w:pPr>",
    `<w:spacing w:after="0" w:line="${title ? 360 : 360}" w:lineRule="${title ? "exact" : "auto"}"/>`,
    title ? "<w:jc w:val=\"center\"/>" : "",
    "</w:pPr>",
    "<w:r>",
    "<w:rPr>",
    "<w:rFonts w:ascii=\"Times New Roman\" w:hAnsi=\"Times New Roman\" w:eastAsia=\"宋体\"/>",
    `<w:sz w:val="${title ? 36 : 21}"/>`,
    `<w:szCs w:val="${title ? 36 : 21}"/>`,
    bold ? "<w:b/>" : "",
    costumeChange ? "<w:shd w:val=\"clear\" w:color=\"auto\" w:fill=\"FFFF00\"/>" : "",
    "</w:rPr>",
    `<w:t xml:space="preserve">${escapeXml(clean)}</w:t>`,
    "</w:r>",
    "</w:p>"
  ].join("");
}

function buildParagraphsXml(content) {
  const lines = String(content || "")
    .replace(/\r\n?/g, "\n")
    .split("\n");
  const firstContentIndex = lines.findIndex((line) => {
    const clean = String(line || "").replace(/^#{1,6}\s*/, "").replace(/\*\*/g, "").trim();
    return clean && clean !== "---";
  });
  const firstLine = firstContentIndex >= 0
    ? lines[firstContentIndex].replace(/^#{1,6}\s*/, "").replace(/\*\*/g, "").trim()
    : "";
  const hasTitle = Boolean(firstLine)
    && !/^(剧本信息|剧情简介：?|故事大纲|人物设定|正文|附录：|第\s*\d+\s*集|\d+\s*[-－]\s*\d+)/.test(firstLine);
  const paragraphs = lines
    .map((line, index) => paragraphXml(line, {
      title: hasTitle && index === firstContentIndex
    }))
    .join("");
  return paragraphs;
}

function createDocxBuffer(title, documentXml) {
  const contentTypes = [
    "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>",
    "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">",
    "<Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>",
    "<Default Extension=\"xml\" ContentType=\"application/xml\"/>",
    "<Override PartName=\"/word/document.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml\"/>",
    "<Override PartName=\"/docProps/core.xml\" ContentType=\"application/vnd.openxmlformats-package.core-properties+xml\"/>",
    "</Types>"
  ].join("");
  const relationships = [
    "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>",
    "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">",
    "<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"word/document.xml\"/>",
    "<Relationship Id=\"rId2\" Type=\"http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties\" Target=\"docProps/core.xml\"/>",
    "</Relationships>"
  ].join("");
  const core = [
    "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>",
    "<cp:coreProperties xmlns:cp=\"http://schemas.openxmlformats.org/package/2006/metadata/core-properties\" xmlns:dc=\"http://purl.org/dc/elements/1.1/\">",
    `<dc:title>${escapeXml(title || "完整剧本")}</dc:title>`,
    "<dc:creator>InkScript 墨剧工坊</dc:creator>",
    "</cp:coreProperties>"
  ].join("");
  return createZip([
    { name: "[Content_Types].xml", data: contentTypes },
    { name: "_rels/.rels", data: relationships },
    { name: "docProps/core.xml", data: core },
    { name: "word/document.xml", data: documentXml }
  ]);
}

export function createSimpleDocxBuffer(title, content) {
  const paragraphs = buildParagraphsXml(content);
  const documentXml = [
    "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>",
    "<w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\">",
    "<w:body>",
    paragraphs,
    "<w:sectPr>",
    "<w:pgSz w:w=\"12240\" w:h=\"15840\"/>",
    "<w:pgMar w:top=\"1440\" w:right=\"1800\" w:bottom=\"1440\" w:left=\"1800\" w:header=\"720\" w:footer=\"720\" w:gutter=\"0\"/>",
    "</w:sectPr>",
    "</w:body>",
    "</w:document>"
  ].join("");
  return createDocxBuffer(title, documentXml);
}

function readZipEntry(buffer, entryName) {
  let eocd = -1;
  for (let index = buffer.length - 22; index >= 0; index -= 1) {
    if (buffer.readUInt32LE(index) === 0x06054b50) {
      eocd = index;
      break;
    }
  }
  if (eocd < 0) throw new Error("Invalid docx: EOCD not found");
  const count = buffer.readUInt16LE(eocd + 10);
  let offset = buffer.readUInt32LE(eocd + 16);
  for (let index = 0; index < count; index += 1) {
    if (buffer.readUInt32LE(offset) !== 0x02014b50) throw new Error("Invalid docx: central directory");
    const method = buffer.readUInt16LE(offset + 10);
    const compressedSize = buffer.readUInt32LE(offset + 20);
    const nameLength = buffer.readUInt16LE(offset + 28);
    const extraLength = buffer.readUInt16LE(offset + 30);
    const commentLength = buffer.readUInt16LE(offset + 32);
    const localOffset = buffer.readUInt32LE(offset + 42);
    const name = buffer.subarray(offset + 46, offset + 46 + nameLength).toString("utf8");
    if (name === entryName) {
      const localNameLength = buffer.readUInt16LE(localOffset + 26);
      const localExtraLength = buffer.readUInt16LE(localOffset + 28);
      const dataStart = localOffset + 30 + localNameLength + localExtraLength;
      const compressed = buffer.subarray(dataStart, dataStart + compressedSize);
      if (method === 0) return compressed;
      if (method === 8) return inflateRawSync(compressed);
      throw new Error(`Unsupported docx compression method: ${method}`);
    }
    offset += 46 + nameLength + extraLength + commentLength;
  }
  throw new Error(`Invalid docx: missing ${entryName}`);
}

export function readDocxDocumentXml(buffer) {
  return readZipEntry(buffer, "word/document.xml").toString("utf8");
}

export function appendSimpleDocxBuffer(existingBuffer, content) {
  const documentXml = readZipEntry(existingBuffer, "word/document.xml").toString("utf8");
  const paragraphs = buildParagraphsXml(content);
  const sectIndex = documentXml.lastIndexOf("<w:sectPr");
  const bodyIndex = documentXml.lastIndexOf("</w:body>");
  const insertAt = sectIndex >= 0 ? sectIndex : bodyIndex;
  if (insertAt < 0) throw new Error("Invalid docx: body not found");
  const updatedXml = `${documentXml.slice(0, insertAt)}${paragraphs}${documentXml.slice(insertAt)}`;
  return createDocxBuffer("完整剧本", updatedXml);
}
