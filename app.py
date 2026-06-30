import os
import json
from flask import Flask, render_template, request, jsonify, make_response
import fitz
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

UPLOAD_FOLDER = "uploads"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

@app.route("/")
def index():
    response = make_response(render_template("index.html"))
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response

@app.route("/upload", methods=["POST"])
def upload():
    files = request.files.getlist("pdfs")
    subject = request.form.get("subject")
    all_text = ""

    for file in files:
        path = os.path.join(app.config["UPLOAD_FOLDER"], file.filename)
        file.save(path)
        doc = fitz.open(path)
        for page in doc:
            all_text += page.get_text()

    identify_prompt = f"""You are an expert in Indian law and judicial services exams.

Below is text from a previous year question paper which contains MIXED questions from multiple legal subjects (BNS, BNSS, BSA, IPC, CrPC etc.) with no headings to separate them.

Your task: Read through this text and extract ONLY the questions that explicitly belong to the subject "{subject}" by name or direct reference.

IMPORTANT RULES:
- BNS (Bharatiya Nyaya Sanhita) and IPC (Indian Penal Code) are DIFFERENT subjects, even though BNS replaced IPC in 2024. Do NOT treat IPC questions as BNS questions or vice versa.
- BNSS (Bharatiya Nagarik Suraksha Sanhita) and CrPC (Code of Criminal Procedure) are DIFFERENT subjects. Do NOT treat one as the other.
- BSA (Bharatiya Sakshya Adhiniyam) and Indian Evidence Act are DIFFERENT subjects. Do NOT treat one as the other.
- Only extract a question if it is clearly testing "{subject}" specifically, not a related or predecessor law.

Return ONLY the extracted questions as plain text, nothing else. If you find no questions for this subject, return exactly "NONE_FOUND" and nothing else.

Paper text:
{all_text[:50000]}
"""

    identify_response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": identify_prompt}]
    )

    subject_questions = identify_response.choices[0].message.content.strip()

    if subject_questions == "NONE_FOUND":
        return jsonify({
            "error": "no_questions_found",
            "message": f"No questions found for {subject} in the uploaded papers."
        })

    generate_prompt = f"""You are an expert exam paper analyst for Indian judicial services exams.

Below are real previous year questions for the {subject} subject only.

Your task:
1. Analyse the style, difficulty level, and pattern of these questions
2. Generate 5 new MCQs in the EXACT same style for {subject}
3. Each MCQ must have 4 options and one correct answer

Return ONLY valid JSON in this exact format, nothing else:
{{
  "questions": [
    {{
      "question": "question text here",
      "options": ["option A", "option B", "option C", "option D"],
      "correct_answer": "option A"
    }}
  ]
}}

Real previous year {subject} questions:
{subject_questions}
"""

    generate_response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": generate_prompt}]
    )

    result_text = generate_response.choices[0].message.content
    result_text = result_text.replace("```json", "").replace("```", "").strip()
    questions_data = json.loads(result_text)

    return jsonify(questions_data)

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5001)