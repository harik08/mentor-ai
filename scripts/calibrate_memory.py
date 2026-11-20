"""Offline calibration on a copy; no original-index writes or cloud model calls."""
import hashlib
import json
from pathlib import Path
import shutil
import statistics
import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[1]


def main():
    source = ROOT / 'app/db/chroma'
    destination = ROOT / '.checks/chroma-calibration'
    fingerprints = {str(path.relative_to(source)): hashlib.sha256(path.read_bytes()).hexdigest() for path in source.rglob('*') if path.is_file()}
    if not destination.exists():
        shutil.copytree(source, destination)
    model = SentenceTransformer(str(ROOT / 'app/models/all-MiniLM-L6-v2'), local_files_only=True)
    client = chromadb.PersistentClient(path=str(destination), settings=Settings(anonymized_telemetry=False))
    collection = client.get_collection('user_conversations')
    records = collection.get(include=['documents', 'metadatas'])
    positives = []
    for record_id, document in zip(records['ids'], records['documents']):
        user = document.split('Friend replied:', 1)[0].removeprefix('User said:').strip()
        if len(user.split()) < 15 or len(user) > 1200:
            continue
        positives.append((record_id, user))
        if len(positives) == 12:
            break
    positive_scores = []
    ranks = []
    for expected_id, query in positives:
        result = collection.query(query_embeddings=model.encode([query]).tolist(), n_results=10, include=['distances'])
        ids, distances = result['ids'][0], result['distances'][0]
        ranks.append(ids.index(expected_id) + 1 if expected_id in ids else None)
        if expected_id in ids:
            positive_scores.append(distances[ids.index(expected_id)])
    negatives = [
        'Explain manganese catalysis in synthetic zeolite microreactors',
        'Tell me the migration pattern of the Antarctic emperor penguin',
        'What are the Gothic manuscript variations in medieval Icelandic law?',
        'Calculate a binary neutron star gravitational wave chirp mass',
        'Which pollen grains are preserved in Miocene sedimentary cores?',
        'How does a clarinet reed change its overtone spectrum?',
    ]
    result = collection.query(query_embeddings=model.encode(negatives).tolist(), n_results=1, include=['distances'])
    negative_scores = [scores[0] for scores in result['distances']]
    # These controls estimate a cutoff; matching copied text is easier than real paraphrase recall.
    separation = bool(positive_scores) and max(positive_scores) < min(negative_scores)
    cutoff = round((max(positive_scores) + min(negative_scores)) / 2, 4) if separation else None
    report = {'original_file_count': len(fingerprints), 'copy_document_count': collection.count(),
              'metric': 'squared_l2', 'encoder_max_tokens': model.max_seq_length,
              'known_pair_count': len(positives), 'known_pairs_found_top10': sum(rank is not None for rank in ranks),
              'known_pair_ranks': ranks, 'positive_distances': positive_scores, 'negative_nearest_distances': negative_scores,
              'old_cutoff': 0.65, 'old_cutoff_positive_recall': sum(score <= 0.65 for score in positive_scores) / len(positives) if positives else 0,
              'controls_separate': separation, 'candidate_cutoff': cutoff,
              'limitation': 'Known positive queries use user text from indexed interactions. Controls are synthetic unrelated queries; this is not a general relevance guarantee.'}
    after = {str(path.relative_to(source)): hashlib.sha256(path.read_bytes()).hexdigest() for path in source.rglob('*') if path.is_file()}
    assert fingerprints == after, 'The original index changed'
    report['original_index_unchanged'] = True
    (ROOT / '.checks/memory-calibration.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
