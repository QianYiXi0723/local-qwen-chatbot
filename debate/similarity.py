"""两个方法都接收一组句子，返回两两比较的分数表。分数越大，越相似。"""

from functools import lru_cache
from collections import Counter
from math import log, sqrt
from pathlib import Path


def tfidf(sentences):
    # 例如“没有外网”拆成“没有”“有外”“外网”。不需要安装中文分词库。
    counts = []
    document_count = Counter()
    for text in sentences:
        words = []
        for i in range(len(text) - 1):
            words.append(text[i:i + 2])
        counts.append(Counter(words))
        document_count.update(set(words))  # 同一句里出现多次，也只算一篇

    # TF 是词出现的次数。IDF 让每句话都有的词权重低一些。
    vectors = []
    for count in counts:
        vector = {}
        for word, times in count.items():
            idf = log((1 + len(sentences)) / (1 + document_count[word])) + 1
            vector[word] = times * idf
        length = sqrt(sum(weight ** 2 for weight in vector.values()))
        for word in vector:
            vector[word] /= length
        vectors.append(vector)

    # 两个向量已经除以各自的长度，点积就是余弦相似度。
    scores = []
    for left in vectors:
        row = []
        for right in vectors:
            score = 0
            for word, weight in left.items():
                score += weight * right.get(word, 0)
            row.append(score)
        scores.append(row)
    return scores


@lru_cache(maxsize=1)
def load_embedding():
    # 只在测试 Embedding 时加载一次。TF-IDF 不承担这些库的启动开销。
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    folder = Path(__file__).parent / "model"
    tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tokenizer.enable_padding()
    settings = ort.SessionOptions()
    settings.intra_op_num_threads = 1
    model = ort.InferenceSession(str(folder / "model_quantized.onnx"), settings,
                                 providers=["CPUExecutionProvider"])

    def embedding(sentences):
        # 一次处理全组句子。三个输入分别表示字词编号、有效位置和句子分段。
        tokens = tokenizer.encode_batch(sentences)
        inputs = {
            "input_ids": np.array([t.ids for t in tokens], dtype=np.int64),
            "attention_mask": np.array([t.attention_mask for t in tokens], dtype=np.int64),
            "token_type_ids": np.array([t.type_ids for t in tokens], dtype=np.int64),
        }
        output = model.run(None, inputs)[0]
        vectors = output[:, 0, :]  # BGE 用每句话第一个位置 [CLS] 的向量表示整句
        vectors = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
        return (vectors @ vectors.T).tolist()  # 一次算出所有余弦相似度

    return embedding
