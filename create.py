import os
import json
import fitz  # PyMuPDF
from docx import Document
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

# --- Global config ---
TRAINING_FOLDER = "training"
GENERATED_FOLDER = "generated"
STUDY_GUIDE_JSON = "generated/studyGuide.json"
QUIZ_QUESTIONS_JSON = "generated/quizQuestions.json"
QUESTION_COUNT = 100
MAX_TOTAL_TRAINING_SIZE_MB = 500
CHUNK_SIZE = 8000  # Characters per chunk sent to the model

# Add extra instructions, course context, difficulty preferences, etc.
ADDITIONAL_CONTEXT = ""

# --- OpenAI client ---
apiKey = os.getenv("OPENAI_API_KEY", "").strip()
modelName = os.getenv("OPENAI_MODEL", "").strip()

client = OpenAI(api_key=apiKey)


def scanTrainingFiles():
    validExtensions = {".pdf", ".docx", ".txt"}
    files = []

    for entry in os.scandir(TRAINING_FOLDER):
        if entry.is_file():
            ext = os.path.splitext(entry.name)[1].lower()
            if ext in validExtensions:
                files.append(entry.path)

    return sorted(files)


def checkTotalSize(filePaths):
    totalBytes = sum(os.path.getsize(p) for p in filePaths)
    totalMB = totalBytes / (1024 * 1024)

    if totalMB > MAX_TOTAL_TRAINING_SIZE_MB:
        raise ValueError(
            f"Combined training file size is {totalMB:.1f} MB, which exceeds the "
            f"{MAX_TOTAL_TRAINING_SIZE_MB} MB limit. Remove some files and try again."
        )

    return totalMB


def extractTextFromTxt(filePath):
    try:
        with open(filePath, "r", encoding="utf-8") as f:
            return f.read()
    except UnicodeDecodeError:
        with open(filePath, "r", encoding="latin-1") as f:
            return f.read()


def extractTextFromDocx(filePath):
    doc = Document(filePath)
    parts = []

    for paragraph in doc.paragraphs:
        if paragraph.text.strip():
            parts.append(paragraph.text)

    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    parts.append(cell.text)

    return "\n".join(parts)


def extractTextFromPdf(filePath):
    doc = fitz.open(filePath)
    parts = []

    for page in doc:
        text = page.get_text()
        if text.strip():
            parts.append(text)

    doc.close()
    return "\n".join(parts)


def extractText(filePath):
    ext = os.path.splitext(filePath)[1].lower()

    if ext == ".txt":
        return extractTextFromTxt(filePath)
    elif ext == ".docx":
        return extractTextFromDocx(filePath)
    elif ext == ".pdf":
        return extractTextFromPdf(filePath)

    return ""


def chunkText(text):
    chunks = []

    for i in range(0, len(text), CHUNK_SIZE):
        chunk = text[i:i + CHUNK_SIZE].strip()
        if chunk:
            chunks.append(chunk)

    return chunks


def processChunk(chunk, questionCount):
    contextNote = (
        f"\nAdditional context from the developer: {ADDITIONAL_CONTEXT}\n"
        if ADDITIONAL_CONTEXT
        else ""
    )

    prompt = f"""You are creating educational study materials from the following training content.
{contextNote}
Generate two things:
1. One or more study guide sections that cover the main topics in this content.
2. Exactly {questionCount} multiple choice quiz questions based on this content.

Each question must have exactly 4 answer choices, one correct answer, and three plausible distractors.
Adapt difficulty to the complexity of the source material.

Return ONLY valid JSON in this exact format (no extra text, no markdown fences):
{{
    "sections": [
        {{
            "heading": "Section Title",
            "summary": "A formal 2-4 sentence summary of this section.",
            "keyPoints": [
                "Key point one.",
                "Key point two."
            ],
            "terms": [
                {{
                    "term": "Important Term",
                    "definition": "Clear, formal definition."
                }}
            ],
            "examples": [
                "Optional illustrative example."
            ]
        }}
    ],
    "questions": [
        {{
            "question": "Full question text?",
            "choices": ["Choice A", "Choice B", "Choice C", "Choice D"],
            "correctAnswer": "Choice A",
            "explanation": "Brief explanation of why this answer is correct.",
            "sourceTopic": "Topic label"
        }}
    ]
}}

Training content:
{chunk}"""

    response = client.chat.completions.create(
        model=modelName,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
    )

    content = response.choices[0].message.content
    return json.loads(content)


def generateTitleAndOverview(sections):
    headings = [s.get("heading", "") for s in sections if s.get("heading")]
    headingList = "\n".join(f"- {h}" for h in headings[:30])

    prompt = f"""Based on the following section headings from a study guide, generate a concise title, subtitle, and overview paragraph for the full guide.

Section headings:
{headingList}

Return ONLY valid JSON (no markdown fences):
{{
    "title": "Formal Study Guide Title",
    "subtitle": "Subtitle or course/topic name",
    "overview": "A formal 3-5 sentence overview of what this study guide covers and what the reader will learn."
}}"""

    response = client.chat.completions.create(
        model=modelName,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
    )

    content = response.choices[0].message.content
    return json.loads(content)


def main():
    print("=" * 60)
    print("Study Guide & Quiz Generator")
    print("=" * 60)

    if not apiKey:
        print("Error: OPENAI_API_KEY is not set in .env.")
        return

    if not modelName:
        print("Error: OPENAI_MODEL is not set in .env.")
        return

    print(f"Model: {modelName}")
    print()

    print("Scanning training folder...")
    filePaths = scanTrainingFiles()

    if not filePaths:
        print(
            "No valid training files found (.pdf, .docx, .txt).\n"
            "Add files to the training/ folder and run this script again."
        )
        return

    print(f"Found {len(filePaths)} file(s):")
    for p in filePaths:
        print(f"  - {os.path.basename(p)}")
    print()

    totalMB = checkTotalSize(filePaths)
    print(f"Total size: {totalMB:.2f} MB")
    print()

    allText = ""

    for filePath in filePaths:
        fileName = os.path.basename(filePath)
        print(f"Extracting text from: {fileName}")

        try:
            text = extractText(filePath)

            if text.strip():
                allText += f"\n\n=== {fileName} ===\n\n{text}"
                print(f"  Extracted {len(text):,} characters.")
            else:
                print(f"  Warning: No text could be extracted from {fileName}. Skipping.")

        except Exception as e:
            print(f"  Warning: Could not read {fileName}: {e}. Skipping.")

    if not allText.strip():
        print("\nNo text could be extracted from any training files. Stopping.")
        return

    print(f"\nTotal extracted text: {len(allText):,} characters.")

    chunks = chunkText(allText)
    print(f"Split into {len(chunks)} chunk(s) of up to {CHUNK_SIZE} characters each.")
    print()

    questionsPerChunk = max(1, QUESTION_COUNT // len(chunks))
    extraQuestions = QUESTION_COUNT % len(chunks)

    allSections = []
    allQuestions = []

    for i, chunk in enumerate(chunks):
        chunkQuestionCount = questionsPerChunk + (extraQuestions if i == 0 else 0)

        print(f"Processing chunk {i + 1}/{len(chunks)} ({chunkQuestionCount} questions)...")

        try:
            result = processChunk(chunk, chunkQuestionCount)

            sections = result.get("sections", [])
            if not isinstance(sections, list):
                sections = []

            questions = result.get("questions", [])
            if not isinstance(questions, list):
                questions = []

            allSections.extend(sections)
            allQuestions.extend(questions)

            print(f"  Got {len(sections)} section(s) and {len(questions)} question(s).")

        except Exception as e:
            print(f"  Warning: Failed to process chunk {i + 1}: {e}. Skipping.")

    if not allSections and not allQuestions:
        print("\nNo content was generated. Check your API key and model name.")
        return

    print()
    print("Generating study guide title and overview...")

    try:
        titleData = generateTitleAndOverview(allSections)
    except Exception as e:
        print(f"Warning: Could not generate title/overview: {e}. Using defaults.")
        titleData = {
            "title": "Study Guide",
            "subtitle": "Generated from Training Materials",
            "overview": "This study guide was generated from the provided training materials.",
        }

    studyGuide = {
        "title": titleData.get("title", "Study Guide"),
        "subtitle": titleData.get("subtitle", "Generated from Training Materials"),
        "overview": titleData.get("overview", ""),
        "sections": allSections,
    }

    finalQuestions = allQuestions[:QUESTION_COUNT]

    quizData = {
        "questions": [
            {**q, "id": idx + 1}
            for idx, q in enumerate(finalQuestions)
        ]
    }

    os.makedirs(GENERATED_FOLDER, exist_ok=True)

    with open(STUDY_GUIDE_JSON, "w", encoding="utf-8") as f:
        json.dump(studyGuide, f, indent=2, ensure_ascii=False)

    print(f"Study guide saved to: {STUDY_GUIDE_JSON}")
    print(f"  {len(allSections)} section(s) generated.")

    with open(QUIZ_QUESTIONS_JSON, "w", encoding="utf-8") as f:
        json.dump(quizData, f, indent=2, ensure_ascii=False)

    print(f"Quiz questions saved to: {QUIZ_QUESTIONS_JSON}")
    print(f"  {len(finalQuestions)} question(s) generated.")

    print()
    print("Done. Run `python app.py` to start the study app.")
    print("=" * 60)


if __name__ == "__main__":
    main()
