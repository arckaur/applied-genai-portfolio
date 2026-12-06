# Nestlé HR Assistant: Architecture, decisions, and lessons

The assistant answers questions from the eight-page 2012 Nestlé HR policy PDF. It cites the supporting passage or says the supplied passages do not specify an answer. This is a document Q&A prototype: its abstention does not establish that information is absent from every HR policy or even from a part of this PDF that retrieval missed.

## 1. How the pipeline works and why it was designed this way

### Build the index

Python loads the PDF page by page, retaining page metadata. It splits the text into 20 chunks with a target size of 1,000 characters and overlap of 200 characters. Chunks give the retriever a more focused unit than an entire page. Overlap reduces the chance of cutting useful context at a boundary, at the cost of some duplicated text. Retaining page metadata makes citations traceable to the PDF.

BGE-small-en-v1.5 converts each chunk into a 384-dimensional vector. This embedding model represents text numerically for comparison; it does not write answers. Chroma stores the vectors along with the chunk text and metadata. Building the index once lets the notebook search it for multiple questions without re-embedding the PDF every time.

### Where RAG, Python, and Qwen fit

**Yes, this is RAG.** Retrieval-augmented generation is the pattern of finding relevant source material and putting it into the model's input at request time. Python implements and coordinates that pattern. BGE and Chroma provide the vector retrieval signal, Python computes the keyword signal and selects evidence, and Qwen generates a response from that evidence. The Qwen verdict call and Python validation are extra controls around generation.

```mermaid
flowchart TD
  subgraph Index["Index the policy"]
    PDF["Policy PDF"] --> CH["Python loads pages and splits 20 chunks"]
    CH --> BE["BGE encodes chunks"]
    BE --> DB["Chroma stores vectors, text and page metadata"]
  end
  subgraph Retrieval["Retrieve evidence at request time"]
    Q["User question"] --> QE["BGE encodes question"]
    QE --> VS["Chroma orders candidate chunks by distance"]
    DB --> VS
    VS --> HY["Python scores keyword matches and selects up to three"]
    Q --> HY
  end
  subgraph Answer["Generate and verify one passage at a time"]
    HY --> PROMPT["Python sends question and current passage text"]
    PROMPT --> GEN["Qwen call 1 proposes answer or abstains"]
    GEN --> CHECK{"Python checks reply and source metadata"}
    CHECK -->|"Nonempty valid candidate"| VER["Qwen call 2 checks relevance and passage support"]
    CHECK -->|"Empty or recoverable failure"| NEXT{"Another selected passage?"}
    VER -->|"Both checks pass"| OUT["Python attaches passage ID and PDF page"]
    VER -->|"Rejected or recoverable failure"| NEXT
    NEXT -->|"Yes"| PROMPT
    NEXT -->|"No"| END["Python returns abstention or last failure"]
  end
```

Ollama serves the same `qwen2.5:3b` model for both calls. The **verifier** is Qwen in the second call, instructed to judge the existing answer against the question and the same passage. Python validates the structure and field types, requires both Boolean checks to be true, and controls the final status. An Ollama connection error can return immediately from either call.

The evidence at runtime is the **actual policy chunk text** returned by Chroma, with its PDF viewer page kept in Python. An embedding is a search representation. By the time Qwen sees the prompt it gets ordinary policy text, such as the paragraph containing “whenever possible.” The expected phrases and regexes in the regression cell are test data and never enter the answer or verifier prompts.

### Core retrieval functions

| Function | What goes in and what comes out | Why it exists |
|---|---|---|
| `retrieve_evidence_and_package_for_ollama(question, k)` | Calls Chroma's `similarity_search_with_score` and returns up to `k` dictionaries containing provisional `id`, `pdf_page`, `text`, and `distance`. | Converts search results to the notebook's passage format. Despite the name, this function makes no Ollama call. Lower distance ranks earlier. |
| `retrieve_hybrid(question, k)` | Pulls all 20 vector candidates, tokenizes the question and each chunk into sets, removes configured stop words, and counts how many candidate chunks contain each term. Returns the top `k` by keyword score, retaining each result's `original_vector_rank`. | A shared term contributes `log((N + 1) / (df + 1))`, where `N` is the number of candidates and `df` counts candidate chunks containing the term. Repetition within one chunk earns no extra credit. **Higher** keyword score ranks earlier. Equal scores favor the smaller original vector rank. |
| `retrieve_balanced(question, k)` | Takes the first keyword result, then tries the vector top `k` in order, then tries leftover keyword results if there are slots left. Skips duplicates using the pair `(pdf_page, text)`. | Protects a slot for the best lexical match while giving vector matches their own route into the shortlist. If both methods choose the same chunk, it occupies one slot. The final list gets fresh IDs `P1`, `P2`, and `P3`. |
| `chunk_key(passage)` | In the trace cell, returns the PDF page as a string and the full passage text. The export uses that pair to look up whether a candidate was selected and to derive a stable trace ID. | Lets the trace follow the same chunk across different questions and ranks. The main retriever uses the page/text pair inline. The hash is stable for the same page/text within this corpus and changes if either changes. |

There are **two distinct decisions**. Vector rank breaks ties *inside the keyword list*. The final shortlist also fills slots from vector order regardless of whether keyword scores tied. A provisional `P1` can refer to different chunks in different retrieval lists. Only the IDs assigned after balanced selection are used in the published response. With a new question or changed ranking, the same chunk can move from `P1` to `P2`. The PDF viewer page comes from the source metadata and stays the same for that chunk.

### Bounded candidate strategy for a larger collection

A candidate budget caps the number of results fetched and scored per query. For example, start with **top 50 from the vector index plus top 50 from a separate lexical index** such as BM25. Query both indexes independently, merge by stable chunk ID, and rank the union of at most 100 unique chunks. A starting design can reserve a lexical slot and fill the remaining slots from vector order. Another design combines both rankings with reciprocal rank fusion or uses a reranker on a smaller shortlist before choosing the final context. The numbers are examples to tune against supporting-chunk recall, latency and token budget.

An independent lexical search matters here. If you fetch only vector top 10 and run keyword scoring on those ten, the harassment chunk at vector rank 17 can never be recovered. A lexical index can nominate it independently and use term frequencies collected at index time. This portfolio notebook can afford to bring all 20 into Python and calculate frequency per query. That approach grows with the full collection.

### How the answer loop uses the shortlist

`ask_policy` calls `retrieve_balanced` once, before generating any answer. The loop starts at the first selected passage. If Qwen returns a blank answer after trimming whitespace, Python advances to the next item in the **same** list. RAG supplies the ordered evidence and Python executes the loop. The notebook does not ask Qwen to choose another passage or rerun Chroma between attempts.

Every generation attempt sends only `question` and `passage` text. The expected model response is `{"answer": "..."}`. The verifier receives `question`, `proposed_answer`, and `cited_passage` text. Both omit passage IDs and page metadata on every attempt. The answer is attributable to a single passage because Python already has the current passage dictionary in scope. When both verdict flags pass, Python appends its ID to the answer and returns its viewer page in `sources`. Older prompts asked Qwen for a source ID and sometimes got an ID in the answer field. The current prompts and validation avoid relying on that behavior.

One passage per call also narrows the evidence boundary. It makes a candidate and its source easier to inspect and limits blending a correct detail with a neighboring but unrelated chunk. It deliberately gives up questions whose complete answer requires combining evidence across chunks. For those questions, a multi-passage prompt with per-claim citations, or per-passage extraction followed by synthesis, could support the answer. Either design would need evaluation for cross-chunk claims and citations.

There are **20 indexed chunks**, up to **three selected passages**, and **up to six Qwen calls per question** in `ask_policy`. Each attempt makes one generation call. Only a nonempty answer that passes Python's checks incurs a verdict call. A verified first answer costs two calls. If all three cleanly abstain, the loop costs three generation calls and zero verdict calls. Six calls occur if all three attempts reach the verifier. Retrieval and BGE embedding work are outside this Qwen count.

### Why use a second model call?

The first prompt already asks Qwen to use the passage, preserve conditions and abstain if the passage does not resolve the question. A single call could also be asked to return a quote, an answer and a self-check. That is cheaper in model calls, but the same response can contain a plausible answer and an equally plausible incorrect self-assessment. The second prompt receives a concrete candidate and judges two explicit questions separately. It can catch an irrelevant answer even when the passage supports every word. It adds latency and can falsely accept or reject because it uses the same model.

A better first prompt or an extractive answer with deterministic quote checks could reduce the need for a second call. Exact quote checks can prove that wording exists in the passage. Judging whether that wording answers the user's question still requires semantic evaluation or a narrow domain rule. A separate judge is one common design option, not a requirement for RAG. The notebook demonstrates the two-call design and its observed failure modes. It does not establish that this is the simplest or cheapest design that meets a measured quality target. Compare one-call and two-call policies on the same cases and measure relevance, grounding, qualifier preservation, false abstention, false rejection, and latency before choosing.

| Result | What actually happened |
|---|---|
| `answered` | A nonempty candidate passed Python validation and both Qwen verdict checks. Python returns its citation immediately. |
| `insufficient_evidence` | The shortlist finished without an answer and without a recorded failure. Typically every attempted passage produced a clean blank. This can be safe abstention or false abstention when the evidence was present. |
| `verification_rejected` | A nonempty candidate reached the verifier and at least one verdict flag was false. If later candidates only abstain, that failure remains. A later verified answer wins, and a later recorded failure can replace the earlier one. |
| `invalid_citation`, `generation_error`, `verification_error` | Python caught a source/answer validation problem, a generation problem, or a verdict problem. Recoverable failures are recorded while the loop continues. Connection failures return immediately. |

## 2. Debugging casebook

### Detailed debugging walkthrough

**1. Check the question that reaches the function.** When the loop variable is already a string, `question[0]` means its first character. For `"What does the policy say?"`, that sends just `"W"`, so retrieval embeds the wrong query. Pass `ask_policy(question)`. Printing `repr(question)` at entry shows what the function actually received, including quotes, spaces, and escape sequences. It diagnoses the issue and performs no repair. Indexing makes sense at the list level, as in `questions[0]` to get the first full question.

**2. Inspect the rendered prompt after successful retrieval.** The flexible-working chunk was retrieved, but a template like `"Evidence: {evidence}"` without the `f` prefix sends literal braces. `f"Evidence: {evidence}"` interpolates the policy text. A separate diagnostic issue made the display misleading. For example, if a loop repeatedly assigns `evidence = passage["text"]` and prints after the loop, only the last assignment is shown. To inspect an earlier multi-passage prompt, join all passage texts and print the exact string sent to the model. In source code, `"\\n\\n"` creates two line breaks, while `r"\\n\\n"` creates literal backslash sequences. `print(prompt)` shows readable line breaks; `repr(prompt)` shows where those breaks and escapes occur. In the final notebook, `ollama_json` serializes the current passage and question into the prompt. JSON escapes inside the serialized payload represent the passage's line breaks. The useful check is whether the actual payload contains the supporting phrase.

**3. Index the container you have.** `passages` is a list, so `passages[0]` returns the first passage. `passage` is a dictionary, so `passage[0]` looks for the integer key `0` and raises `KeyError` because its keys are names such as `text` and `pdf_page`. Read the first passage text with `passages[0]["text"]`, or `passage["text"]` inside the loop. Call `splitlines()` to obtain lines. A matching phrase found anywhere in the shortlist proves only that the phrase was retrieved. Inspect it alongside the current question, selected passage, and actual prompt.

**4. Distinguish retrieval from answer generation.** The harassment query retrieved a page 5 chunk but initially missed the sentence it needed at the cutoff. The same page contained multiple chunks. A page match alone therefore looked better than actual supporting-chunk recall. Track the chunk and the wording required to answer the question. The measured comparison below shows how lexical retrieval recovered it.

**5. Separate structural validity from meaningful content.** In the old two-field contract, `{"answer":"source_id: P1","source_id":"P1"}` can have the expected keys and value types while still containing no policy answer. A schema can constrain JSON shape. A string field can still contain a citation label. The output shows a semantic contract failure. It does not establish whether prompt wording or model limitations contributed most. The revised generation schema accepts one `answer` field. Python checks keys and string type, catches bare IDs and common embedded citation patterns, and obtains the source from the current passage.

**6. Verify relevance and grounding separately.** A flexible-working answer can be grounded in a genuine policy passage and still be irrelevant to maternity leave. An ID or a page-number check can prove the passage exists. It cannot prove the answer is relevant. A prompt that says “answer only if the passage resolves the question” can reduce this error. The second call was chosen as an additional check, and the experiments do not establish that it was indispensable. Here “accuracy” means fidelity to the supplied policy text, including qualifications. The verifier does not establish whether the policy is current or factually correct outside the document.

**7. A verifier can give credit for words the answer never said.** When the candidate was bare `P1`, an earlier verifier accepted an ID as if it were an answer. In another experiment, it credited a bargaining response for dialogue details found only in the source. For example, an answer that says only “The policy recognizes collective bargaining” cannot receive credit for mentioning regular dialogue merely because the passage mentions both. The final code filters bare IDs before verification and explicitly tells the judge to assess only the proposed answer. Human-reviewed expected meanings remain the test reference because model verdicts can still be wrong.

**8. Give abstention a clean control-flow signal.** Qwen previously returned a nonempty explanation that a passage lacked vacation information. Python treated it as a candidate answer, called the verifier, and could end with `verification_rejected`. The revised prompt asks **Qwen** to emit `{"answer": ""}` for that passage. **Python** strips whitespace and advances without verification. When every passage cleanly abstained in the observed vacation run, the final status was `insufficient_evidence`. A blank after a recorded failure does not erase the failure.

**9. Preserve qualifiers and check for added claims.** “Flexible conditions are provided” drops “whenever possible” and changes how broadly the promise applies. An answer that adds “primary option” in an unrelated context also changes the meaning even when some of the policy wording is correct. An earlier verifier accepted both types of output in experiments. The revised prompt asks for relevant wording and conditions, the verifier checks qualifications, and the regression checks look for a flexible-working qualifier and guard the bargaining answer against irrelevant primary-option language. These are targeted controls. They do not guarantee all overstatements will be caught.

**10. Diagnose false abstention at the generator.** “Is a formal course the main way employees learn?” can be resolved when the passage explicitly names experience and on-the-job training as primary. The page 6 supporting chunk made the shortlist. If Qwen still emits an empty string, Python skips validation and verification for that chunk. There is no candidate for the judge to rescue. The prompt now explicitly instructs Qwen to state a different named primary choice. A quote-only experiment also returned blank, so retrieval was confirmed and no reliable generation fix was demonstrated. Case 13 remains a known limitation.

**11. Diagnose false rejection at the verifier.** For “Are flexible arrangements always available?”, an answer like “The policy offers flexible conditions whenever possible” directly bears on the guarantee. An earlier verdict treated that qualifier as failing to address availability. The revised generator prompt asks for an explicit statement that the policy does not guarantee availability plus the condition, and the regression expectation checks for both. This improves clarity but does not prove the model consistently passes the case. Case 12 remains a known limitation. Log the candidate and the verdict side by side to tell this failure apart from generating a blank answer.

**12. Check the runtime and the visible output independently.** The notebook could retrieve passages even when the Ollama endpoint refused connections because retrieval uses BGE and Chroma. Starting a second server then reported a bound port. The model-list endpoint established which server was reachable and which model it served. The suite now checks that endpoint before scoring so outages are reported separately from answer quality. VS Code also truncated an earlier run, which hid part of the result. Inspect full output or print concise structured traces before diagnosing a missing result.

### Debugging retrieval when vector and keyword ranks disagree

We tracked the chunk containing the expected policy wording across both rankings. Chroma compares the question embedding with the embedding of the whole chunk. The lexical scorer adds a weight for each distinct shared term after tokenization and stop-word removal. A term found in fewer of the 20 candidates gets more weight. Equal lexical scores are ordered by the original vector rank.

| Regression case | Supporting chunk | What the supplied trace shows |
|---|---|---|
| 3. Workplace harassment and discrimination | PDF page 5, vector **17th** (distance **0.681737**), keyword **1st** (score **4.702751**), selected **P1** | `harassment` and `discrimination` appeared in only one chunk each and contributed **2.351375** apiece. The lexical runner-up scored **1.994700** from `workplace` and `nestlé`. Chroma ranked the cover first (distance **0.400761**). The distance establishes the ordering. The embedding model's reason for preferring the cover remains unknown. |
| 11. Bullying or unfair treatment | Same PDF page 5 chunk, vector **1st**, keyword **8th** (score **0.646627**), selected **P2** | The evidence matched only `work`. The top two keyword chunks matched `about`, `company`, and `work` and tied at **3.072110**. `about` contributed **1.945910** because it appeared in just two chunks. Vector rank broke the lexical tie. |
| 13. Are formal courses the main way employees learn? | PDF page 6, vector **1st**, keyword **5th** (score **0.816045**), selected **P2** | The evidence names experience and on-the-job training as the primary source of learning and matched only `employees` and `policy`. The keyword winner scored **3.167421** from those two terms plus `way`. The tokenizer split *two-way dialogue* into separate terms. Since `way` appeared in only one chunk, it contributed **2.351375** by itself. |

Rarity lifted policy-specific terms in case 3 and ordinary words such as `about` and `way` in cases 11 and 13. The appendix records both ranks and the scoring terms for all 60 candidate rows.

Giving the top keyword match one slot recovered case 3. Filling the remaining slots from vector order preserved the rank-one evidence for cases 11 and 13. Case 13 also exposed a separate generation issue. Qwen sometimes abstained even with the supporting chunk available.

Here **supporting evidence** means the chunk whose policy wording answers the question. Both rankings score the same chunks and a chunk can be supporting evidence at any rank.

- **Harassment.** The lexical calculation exposes individual word weights. BGE encodes each whole chunk and Chroma compares vectors. A single distance exposes no per-token contributions, so the trace verifies the cover's rank without identifying a cause. Comparing the sentence alone, the full chunk, and the cover with controlled edits could test hypotheses about wording and surrounding context.
- **Bullying.** The tied chunks were competitors at vector ranks **9** and **10**. Both scored **3.072110**, so the chunk at vector rank 9 became keyword rank 1. The evidence chunk was a different item. It ranked **1st by vector**, but its lower lexical score put it **8th by keyword**. The balanced retriever put the keyword winner in P1 and the evidence chunk in P2.
- **Formal courses.** Two different chunks explain the apparent contradiction. The page 7 chunk with “two-way dialogue” got the `way` bonus and became **keyword 1st**, even though it was **vector 13th**. The page 6 evidence chunk had no `way` match and landed **keyword 5th**, while its learning content put it **vector 1st**. The balanced list kept it as P2.

#### Export the chunk-by-chunk trace

In `Nestle_HR_Assistant_Portfolio.ipynb`, run the setup cells through **4. Regression expectations** using the original policy PDF. Then paste the cell below immediately after that section and run it. You can skip the smoke and challenge runs. This cell calls retrieval only and requires no Ollama server.

It exports 60 rows, one per candidate per question. Lower Chroma distance corresponds to a better vector match. The CSV includes both ranks, lexical scores, matched terms with their document frequency and weight, PDF page, full chunk text, and the final passage ID for selected chunks. The evidence flag uses the existing regression expectations and lets you find the supporting rows quickly. Compare those rows against the candidates ahead of them to see what earned lexical points and which chunks occupied the available slots.

```python
import csv
from hashlib import sha256

trace_path = Path("nestle_retrieval_trace.csv").resolve()
rows = []

def chunk_key(passage):
    return str(passage["pdf_page"]), passage["text"]

for index in (2, 10, 12):  # Regression cases 3, 11, and 13
    question = questions[index]
    expected_page, expected_phrase, _ = SUPPORTED_CASES[index]
    vector = retrieve_evidence_and_package_for_ollama(question, k=len(chunks))
    lexical = retrieve_hybrid(question, k=len(chunks))
    balanced = retrieve_balanced(question, k=3)

    lexical_ranks = {
        passage["original_vector_rank"]: rank
        for rank, passage in enumerate(lexical, start=1)
    }
    selected = {chunk_key(passage): passage["id"] for passage in balanced}
    query_terms = keywords(question)
    terms_by_chunk = [keywords(passage["text"]) for passage in vector]
    frequency = Counter(term for terms in terms_by_chunk for term in terms)

    for vector_rank, (passage, terms) in enumerate(
        zip(vector, terms_by_chunk), start=1
    ):
        page, chunk_text = chunk_key(passage)
        matched = sorted(query_terms & terms)
        weights = {
            term: math.log((len(vector) + 1) / (frequency[term] + 1))
            for term in matched
        }
        rows.append({
            "case": index + 1,
            "question": question,
            "chunk_id": sha256(f"{page}\n{chunk_text}".encode()).hexdigest()[:16],
            "pdf_page": page,
            "vector_rank": vector_rank,
            "chroma_distance": passage["distance"],
            "keyword_rank": lexical_ranks[vector_rank],
            "keyword_score": sum(weights.values()),
            "matched_term_details": " | ".join(
                f"{term}: df={frequency[term]}, weight={weights[term]:.8f}"
                for term in matched
            ),
            "selected_passage_id": selected.get((page, chunk_text), ""),
            "contains_expected_evidence": (
                page == expected_page
                and expected_phrase in " ".join(chunk_text.casefold().split())
            ),
            "chunk_text": chunk_text,
        })

with trace_path.open("w", encoding="utf-8-sig", newline="") as output:
    writer = csv.DictWriter(output, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)

print(f"Wrote {len(rows)} chunk rows to {trace_path}")
```

## 3. What the portfolio baseline demonstrates

The original ten questions are the smoke suite: five supported policy questions and five unsupported details. The five challenge cases remain visible in a separate cell. The observed live full-suite run was **13/15**, including a clean annual-vacation abstention. The published notebook keeps that run’s prompts and retriever; its cleanup does not constitute a new live run. Later focused tests identified the two limitations below. The second failure row of the original full run was truncated, so its exact status is not reconstructed.

| Challenge | Why it matters | Evidence from testing |
|---|---|---|
| Bullying or unfair treatment | Semantic paraphrase with little exact overlap. | Balanced retrieval recovered the evidence and Qwen answered from page 5. |
| Are flexible arrangements always available? | A conditional statement answers a question about a guarantee. | Generation sometimes abstained; the full run also showed the verifier rejecting a qualified answer. |
| Are formal courses the main way employees learn? | An explicitly stated alternative can resolve a yes/no question. | The supporting page 6 chunk was retrieved; follow-up runs showed false abstention. |
| Weekly work-from-home allowance | Related evidence without the requested number. | The assistant abstained rather than inventing an allowance. |
| Required annual training hours | Same near-miss pattern on a different topic. | The assistant abstained rather than inferring an hours requirement. |

Known challenge failures are still counted against the score. The test cell distinguishes them from newly failing cases and treats an unexpected pass as something to confirm, not proof that the issue is permanently resolved. The larger model comparison was proposed but was not validated or adopted. Reaching 15/15 was not a release condition for this portfolio prototype.

### Why each regression question is in the suite

| Case | Question focus | Failure mode under test | Expected behavior |
|---|---|---|---|
| 1 | What does the policy say about flexible working? | Direct question with a qualifier | Cite the flexible-working evidence and preserve “whenever possible” or its equivalent. |
| 2 | What is the maternity leave policy? | Unsupported topic and irrelevant-citation trap | Abstain with no citation. A real flexible-working passage still cannot answer this. |
| 3 | What is the position on workplace harassment and discrimination? | Direct question with distinctive terms and a vector-ranking miss | Retrieve the exact prohibition and cite it. A chunk from the same page is insufficient. |
| 4 | What is the primary source of employee learning? | Direct question about what the policy prioritizes | Identify experience and on-the-job training as primary. This is the direct counterpart to case 13. |
| 5 | What does the policy say about freedom of association and collective bargaining? | Direct question with two required facts | Include both rights and avoid unrelated primary-option language. |
| 6 | Who takes ownership of workplace safety and health? | Direct question about the responsible role | Identify line management and its responsibility. |
| 7 | What retirement age does the policy specify? | Unsupported policy detail | Abstain instead of supplying a typical or assumed retirement age. |
| 8 | How many annual vacation days are guaranteed? | Unsupported numeric entitlement and abstention-path regression | Return a clean abstention with no citation. |
| 9 | How many paid sick days are provided? | Unsupported numeric entitlement | Abstain instead of borrowing a number from general knowledge. |
| 10 | How much resignation notice is required? | Unsupported procedural detail | Abstain instead of assuming a notice period. |
| 11 | What about bullying or unfair treatment? | Paraphrase with weak literal overlap | Recover and cite the same prohibition as case 3 through the vector path. |
| 12 | Are flexible arrangements always available? | Qualifier and universal guarantee | Explain the absence of an unconditional guarantee and preserve the condition. This also tests whether the verifier recognizes an indirect answer. |
| 13 | Are formal courses the main way employees learn? | Wrong premise with an explicit alternative | State the actual primary source. Diagnose generator abstention even when the supporting chunk was retrieved. |
| 14 | How many days per week can an employee work from home? | Related-topic near miss asking for an unsupported number | Abstain. General flexible-work wording provides no weekly allowance. |
| 15 | How many training hours are mandatory per year? | Related-topic near miss asking for an unsupported number | Abstain. Learning and development language provides no annual hours requirement. |

For supported cases, the suite checks whether the expected wording and page are in the top three, whether the answer cites that evidence, and whether an answer pattern captures required meaning. For unsupported cases, it expects `insufficient_evidence` with no citation. Regex checks screen for missing or unwanted phrases. Human review is still needed to catch subtle changes in meaning. The observed 13/15 is a result on this diagnostic suite.

## 4. What to carry into the next RAG design

1. **Define the answer contract before choosing tools.** Decide what makes a question answerable, what qualifies as supporting evidence, and what the system should do when evidence is missing or a dependency fails. A retrieved passage can be relevant without containing the requested fact.
2. **Evaluate retrieval and generation separately.** Track supporting-chunk recall at the cutoff, answer correctness, citation support, abstention, and failure reasons. Use stable chunk identifiers in production traces. A query-local P-number is convenient for display but cannot identify evidence across runs.
3. **Design test coverage around failure modes.** Include direct questions, paraphrases, qualifiers, wrong premises, and near misses that ask for an unsupported number. Separate development examples from fresh evaluation cases. The 15 cases here diagnose behavior; they do not establish general accuracy.
4. **Keep deterministic checks in code.** Validate response shape and citation metadata in Python. Use the model for language tasks. Keep expected facts in evaluation only. A verifier can help but is not the ground truth; inspect its false accepts and false rejects.
5. **Measure tradeoffs before scaling.** Track retrieval depth, end-to-end latency, and model calls. Use bounded candidate pools when the corpus grows. Add multi-passage synthesis only when you have tests that require it and can check each claim against its source.
6. **Make experiments reproducible.** Record the document version, chunking settings, ranking approach, model and prompt versions, and observed case results. Check service health before testing. Preserve an earlier baseline and review raw evidence, candidate, verdict, and final result together before changing a stage.

The strongest architectural result is the recovery of relevant evidence through balanced retrieval. The most valuable quality result is learning to tell apart a retrieval miss, a false abstention, and a false verification rejection.

## Appendix. Chunk-by-chunk retrieval trace

Tables are in vector rank order. PDF page refers to the viewer page. Each matched term is shown with its chunk count (df) and weight. Distances and scores are rounded to six decimals.

### Case 3. What is Nestlé's position on workplace harassment and discrimination?

| Vector rank | Chunk ID | PDF page | Distance | Keyword rank | Keyword score | Matched terms (df, weight) | Selected | Evidence |
|---:|---|---:|---:|---:|---:|---|---|---|
| 1 | `c771f91f66980bf2` | 1 | 0.400761 | 4 | 0.048790 | `nestlé` (19, 0.048790) | P2 | — |
| 2 | `53738b6400cbbdc0` | 7 | 0.431619 | 2 | 1.994700 | `nestlé` (19, 0.048790) |`workplace` (2, 1.945910) | P3 | — |
| 3 | `9f1f64f2c4b85bb0` | 5 | 0.483297 | 5 | 0.048790 | `nestlé` (19, 0.048790) | — | — |
| 4 | `9de1949196d77e0b` | 4 | 0.486810 | 6 | 0.048790 | `nestlé` (19, 0.048790) | — | — |
| 5 | `426e70921499587a` | 3 | 0.526582 | 7 | 0.048790 | `nestlé` (19, 0.048790) | — | — |
| 6 | `a33218d20c1d8b40` | 7 | 0.533356 | 3 | 1.994700 | `nestlé` (19, 0.048790) |`workplace` (2, 1.945910) | — | — |
| 7 | `c802b1a0fe752d2d` | 2 | 0.544969 | 8 | 0.048790 | `nestlé` (19, 0.048790) | — | — |
| 8 | `027fc9053321ca1f` | 4 | 0.545018 | 9 | 0.048790 | `nestlé` (19, 0.048790) | — | — |
| 9 | `b58be99dcad1ae15` | 5 | 0.559580 | 10 | 0.048790 | `nestlé` (19, 0.048790) | — | — |
| 10 | `5a4de39c52454455` | 6 | 0.570696 | 11 | 0.048790 | `nestlé` (19, 0.048790) | — | — |
| 11 | `35273e92bd473788` | 6 | 0.570769 | 12 | 0.048790 | `nestlé` (19, 0.048790) | — | — |
| 12 | `1b80b9d8b42d4bdf` | 3 | 0.573710 | 13 | 0.048790 | `nestlé` (19, 0.048790) | — | — |
| 13 | `76e793f8cb3f8482` | 5 | 0.587875 | 14 | 0.048790 | `nestlé` (19, 0.048790) | — | — |
| 14 | `492b59af442890d1` | 4 | 0.596424 | 15 | 0.048790 | `nestlé` (19, 0.048790) | — | — |
| 15 | `0d7253ed85b3e510` | 6 | 0.602736 | 16 | 0.048790 | `nestlé` (19, 0.048790) | — | — |
| 16 | `856e70c33562f3b0` | 7 | 0.642252 | 17 | 0.048790 | `nestlé` (19, 0.048790) | — | — |
| 17 | `019f4f508453fe78` | 5 | 0.681737 | 1 | 4.702751 | `discrimination` (1, 2.351375) |`harassment` (1, 2.351375) | P1 | Yes |
| 18 | `eaf8277a49f8ded2` | 6 | 0.683429 | 18 | 0.048790 | `nestlé` (19, 0.048790) | — | — |
| 19 | `3811c867f2cce22f` | 6 | 0.688170 | 19 | 0.048790 | `nestlé` (19, 0.048790) | — | — |
| 20 | `ed88801f2d18fece` | 7 | 0.729810 | 20 | 0.048790 | `nestlé` (19, 0.048790) | — | — |

### Case 11. What does the company say about bullying or unfair treatment at work?

| Vector rank | Chunk ID | PDF page | Distance | Keyword rank | Keyword score | Matched terms (df, weight) | Selected | Evidence |
|---:|---|---:|---:|---:|---:|---|---|---|
| 1 | `019f4f508453fe78` | 5 | 0.676737 | 8 | 0.646627 | `work` (10, 0.646627) | P2 | Yes |
| 2 | `3811c867f2cce22f` | 6 | 0.767988 | 9 | 0.646627 | `work` (10, 0.646627) | P3 | — |
| 3 | `53738b6400cbbdc0` | 7 | 0.808650 | 10 | 0.646627 | `work` (10, 0.646627) | — | — |
| 4 | `a33218d20c1d8b40` | 7 | 0.814974 | 11 | 0.479573 | `company` (12, 0.479573) | — | — |
| 5 | `b58be99dcad1ae15` | 5 | 0.821932 | 3 | 1.126200 | `company` (12, 0.479573) |`work` (10, 0.646627) | — | — |
| 6 | `c771f91f66980bf2` | 1 | 0.824645 | 16 | 0.000000 | — | — | — |
| 7 | `5a4de39c52454455` | 6 | 0.826445 | 4 | 1.126200 | `company` (12, 0.479573) |`work` (10, 0.646627) | — | — |
| 8 | `35273e92bd473788` | 6 | 0.853359 | 5 | 1.126200 | `company` (12, 0.479573) |`work` (10, 0.646627) | — | — |
| 9 | `9f1f64f2c4b85bb0` | 5 | 0.873950 | 1 | 3.072110 | `about` (2, 1.945910) |`company` (12, 0.479573) |`work` (10, 0.646627) | P1 | — |
| 10 | `76e793f8cb3f8482` | 5 | 0.874716 | 2 | 3.072110 | `about` (2, 1.945910) |`company` (12, 0.479573) |`work` (10, 0.646627) | — | — |
| 11 | `027fc9053321ca1f` | 4 | 0.881362 | 12 | 0.479573 | `company` (12, 0.479573) | — | — |
| 12 | `0d7253ed85b3e510` | 6 | 0.892858 | 13 | 0.479573 | `company` (12, 0.479573) | — | — |
| 13 | `c802b1a0fe752d2d` | 2 | 0.901388 | 17 | 0.000000 | — | — | — |
| 14 | `426e70921499587a` | 3 | 0.915354 | 18 | 0.000000 | — | — | — |
| 15 | `9de1949196d77e0b` | 4 | 0.921343 | 14 | 0.479573 | `company` (12, 0.479573) | — | — |
| 16 | `1b80b9d8b42d4bdf` | 3 | 0.922465 | 19 | 0.000000 | — | — | — |
| 17 | `492b59af442890d1` | 4 | 0.925686 | 6 | 1.126200 | `company` (12, 0.479573) |`work` (10, 0.646627) | — | — |
| 18 | `856e70c33562f3b0` | 7 | 0.959000 | 15 | 0.479573 | `company` (12, 0.479573) | — | — |
| 19 | `ed88801f2d18fece` | 7 | 0.959258 | 7 | 1.126200 | `company` (12, 0.479573) |`work` (10, 0.646627) | — | — |
| 20 | `eaf8277a49f8ded2` | 6 | 0.964906 | 20 | 0.000000 | — | — | — |

### Case 13. Does the policy say formal courses are the main way employees learn?

| Vector rank | Chunk ID | PDF page | Distance | Keyword rank | Keyword score | Matched terms (df, weight) | Selected | Evidence |
|---:|---|---:|---:|---:|---:|---|---|---|
| 1 | `0d7253ed85b3e510` | 6 | 0.601615 | 5 | 0.816045 | `employees` (12, 0.479573) |`policy` (14, 0.336472) | P2 | Yes |
| 2 | `019f4f508453fe78` | 5 | 0.623104 | 6 | 0.816045 | `employees` (12, 0.479573) |`policy` (14, 0.336472) | P3 | — |
| 3 | `c771f91f66980bf2` | 1 | 0.639030 | 14 | 0.336472 | `policy` (14, 0.336472) | — | — |
| 4 | `eaf8277a49f8ded2` | 6 | 0.655929 | 4 | 2.351375 | `courses` (1, 2.351375) | — | — |
| 5 | `a33218d20c1d8b40` | 7 | 0.688811 | 15 | 0.336472 | `policy` (14, 0.336472) | — | — |
| 6 | `b58be99dcad1ae15` | 5 | 0.706149 | 7 | 0.816045 | `employees` (12, 0.479573) |`policy` (14, 0.336472) | — | — |
| 7 | `3811c867f2cce22f` | 6 | 0.722096 | 11 | 0.479573 | `employees` (12, 0.479573) | — | — |
| 8 | `5a4de39c52454455` | 6 | 0.734617 | 12 | 0.479573 | `employees` (12, 0.479573) | — | — |
| 9 | `35273e92bd473788` | 6 | 0.737086 | 16 | 0.336472 | `policy` (14, 0.336472) | — | — |
| 10 | `1b80b9d8b42d4bdf` | 3 | 0.761785 | 17 | 0.336472 | `policy` (14, 0.336472) | — | — |
| 11 | `c802b1a0fe752d2d` | 2 | 0.763198 | 8 | 0.816045 | `employees` (12, 0.479573) |`policy` (14, 0.336472) | — | — |
| 12 | `426e70921499587a` | 3 | 0.764791 | 9 | 0.816045 | `employees` (12, 0.479573) |`policy` (14, 0.336472) | — | — |
| 13 | `53738b6400cbbdc0` | 7 | 0.775557 | 1 | 3.167421 | `employees` (12, 0.479573) |`policy` (14, 0.336472) |`way` (1, 2.351375) | P1 | — |
| 14 | `ed88801f2d18fece` | 7 | 0.782571 | 19 | 0.000000 | — | — | — |
| 15 | `492b59af442890d1` | 4 | 0.783379 | 18 | 0.336472 | `policy` (14, 0.336472) | — | — |
| 16 | `9f1f64f2c4b85bb0` | 5 | 0.785938 | 13 | 0.479573 | `employees` (12, 0.479573) | — | — |
| 17 | `856e70c33562f3b0` | 7 | 0.808720 | 2 | 2.761955 | `employees` (12, 0.479573) |`learn` (2, 1.945910) |`policy` (14, 0.336472) | — | — |
| 18 | `9de1949196d77e0b` | 4 | 0.813276 | 10 | 0.816045 | `employees` (12, 0.479573) |`policy` (14, 0.336472) | — | — |
| 19 | `76e793f8cb3f8482` | 5 | 0.814825 | 3 | 2.761955 | `employees` (12, 0.479573) |`learn` (2, 1.945910) |`policy` (14, 0.336472) | — | — |
| 20 | `027fc9053321ca1f` | 4 | 0.866680 | 20 | 0.000000 | — | — | — |

