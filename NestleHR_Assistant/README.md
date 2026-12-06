# NestleHR_Assistant

Nestlé HR Policy Assistant | RAG & LLM Evaluation
A notebook-based assistant that answers natural-language questions about the Nestlé HR policy document. It retrieves relevant passages, checks that the proposed answer is supported by the cited passage, and reports when the retrieved evidence is insufficient. This is a portfolio prototype built around a specific policy document.
Problem statement
Employees looking for policy guidance may know what they want to ask without knowing the exact language the document uses. A keyword search can miss relevant passages when the question is phrased differently. A language model can introduce a different problem: it may give a plausible answer even when the policy doesn’t support it, particularly when asked about details such as annual leave, retirement age, or notice periods.

The goal was to build an assistant that can find the relevant passage, answer using the supplied evidence, and show the source. When the retrieved passages do not support an answer, the assistant should report insufficient evidence without guessing. The project also needed a way to tell whether a failed answer came from retrieval, generation, or verification.
How the solution works
The notebook splits the PDF into chunks and indexes their BGE embeddings in ChromaDB. It combines vector search, which helps with paraphrased questions, and keyword ranking, which helps surface exact policy terms. It selects up to three distinct passages to check.

Qwen 2.5 3B, running locally through Ollama, generates a candidate answer from one passage at a time. A separate model call checks whether the candidate addresses the question and is supported by that passage. Python attaches the passage ID and PDF page from the retrieved source, so the model doesn’t have to generate the citation. If the retrieved evidence is insufficient, the assistant abstains.
Evaluation and findings
The recorded run passed 10/10 smoke cases and 3/5 challenge cases, for 13/15 overall. The evaluation covered paraphrases, citation checks, policy qualifiers, and questions that asked for details the retrieved passages did not provide.
- Retrieval: The passage on harassment ranked 17th in vector search and 1st in keyword ranking. Combining the rankings also kept vector search results that helped with paraphrased questions.
- Verification: For a question asking whether flexible work is always available, the verifier rejected a response that preserved the policy’s qualifier, “whenever possible.”
- Generation: For a question asking whether formal courses are the main way employees learn, retrieval found the passage identifying experience and on-the-job training as the primary source, but the model still abstained.
The two known failures remain in the evaluation suite. They show why retrieving the right evidence, using it in an answer, and verifying that answer need to be tested separately.

Current scope: The repository contains the core RAG notebook, evaluation cases, and architecture walkthrough. The Gradio interface is planned as a follow-up.
