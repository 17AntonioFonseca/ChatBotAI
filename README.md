# PDF Chatbot (RAG) with Gemini

A web app that lets you upload a PDF and ask questions about it. Answers are generated **only from the document's content**, using Retrieval-Augmented Generation (RAG) with Google's Gemini API.

Built as a learning project while following the *Generative AI for Beginners* course on Udemy (Aakriti E-Learning). The original course code used the OpenAI API; I adapted it to run on the **Gemini API free tier**, so it can be used without paid credits.

<img width="1919" height="1199" alt="Screenshot_1" src="https://github.com/user-attachments/assets/8fbdb6a8-2401-411b-9bbc-8fd4e7d81557" />


## Features

- Upload a text-based PDF from the sidebar
- Ask questions in natural language (English or Portuguese)
- Answers grounded in the document, with a polite fallback when the information is not in the PDF
- Document processing is cached, so asking several questions does not re-compute embeddings each time

## How it works

```
PDF → text extraction → chunking → embeddings → FAISS vector store
                                                        ↓
Question → embedding → similarity search (MMR, top 4) → prompt + context → Gemini → answer
```

1. **Extraction:** `pdfplumber` reads the text of each page.
2. **Chunking:** `RecursiveCharacterTextSplitter` splits the text into chunks of 1000 characters with 200 overlap.
3. **Embeddings and storage:** each chunk is embedded with `gemini-embedding-001` and stored in an in-memory FAISS index.
4. **Retrieval:** for each question, the 4 most relevant chunks are retrieved (MMR search to reduce redundancy).
5. **Generation:** the chunks and the question go into a prompt that instructs the model to answer only from the context.

## Tech stack

- Python
- [Streamlit](https://streamlit.io/) (UI)
- [LangChain](https://www.langchain.com/) (pipeline orchestration)
- [FAISS](https://github.com/facebookresearch/faiss) (vector search)
- [pdfplumber](https://github.com/jsvine/pdfplumber) (PDF text extraction)
- [Google Gemini API](https://ai.google.dev/) (embeddings and LLM)

## Getting started

### Prerequisites

- Python 3.10 or newer
- A Gemini API key (free, no credit card needed): create one at [Google AI Studio](https://aistudio.google.com/)

### Installation

```bash
git clone https://github.com/17AntonioFonseca/ChatBotAI.git
cd ChatBotAI

python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

### Configure your API key

The key is read from the `GOOGLE_API_KEY` environment variable, so it never lives in the code.

```bash
# Windows (PowerShell) - then reopen your terminal / IDE
setx GOOGLE_API_KEY "your_key_here"

# macOS / Linux
export GOOGLE_API_KEY="your_key_here"
```

### Run

```bash
streamlit run app.py
```

The app opens at `http://localhost:8501`. Upload a PDF in the sidebar and start asking questions.

## Project structure

```
.
├── app.py             # Streamlit app and RAG pipeline
├── requirements.txt   # Python dependencies
├── .gitignore
└── README.md
```

## Limitations

- Works with **text-based PDFs** only. Scanned PDFs (images) need OCR first.
- Designed for short documents. The free tier of the Gemini API has request limits, so very large files may hit rate limits.
- The vector store lives in memory and is rebuilt when the app restarts.
- Model names change over time. If you get a "model not found" error, update the model name in `app.py` to one available for your API key.

## Ideas for improvement

- Conversation history
- Support for multiple PDFs
- Showing the source pages used in each answer
- Deploying to Streamlit Community Cloud

## Acknowledgements

Based on the chatbot module of the *Generative AI for Beginners* course by Aakriti E-Learning on Udemy. Adapted from OpenAI to Google Gemini, with secure API key handling and cached document processing.

## Author

**António Fonseca**: [LinkedIn](https://www.linkedin.com/in/ant%C3%B3nio-fonseca-ba2a503a8/) · [GitHub](https://github.com/17AntonioFonseca)
