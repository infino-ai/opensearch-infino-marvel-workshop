"""Add MiniLM vectors (normalized, 384-d) to chunks.parquet -> chunks_minilm.parquet."""
import sys
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from sentence_transformers import SentenceTransformer

src, dst = sys.argv[1], sys.argv[2]
t = pq.read_table(src)
m = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
m.max_seq_length = 128  # same limit as the model inside OpenSearch, so vectors match
v = m.encode(t.column("text").to_pylist(), batch_size=256, normalize_embeddings=True,
             show_progress_bar=False).astype(np.float32)
t = t.append_column("embedding", pa.FixedSizeListArray.from_arrays(pa.array(v.reshape(-1)), 384))
pq.write_table(t, dst, compression="zstd")
print("wrote", dst, t.num_rows)
