"""Extract up to five public post terms without collecting private search text."""

import re
from functools import lru_cache

from flask import current_app


@lru_cache(maxsize=2)
def _extractor(cache_dir):
    import jieba
    from jieba.analyse import TFIDF

    tokenizer = jieba.Tokenizer()
    tokenizer.tmp_dir = cache_dir
    extractor = TFIDF()
    extractor.tokenizer = tokenizer
    extractor.stop_words = extractor.stop_words | {
        "今天",
        "一下",
        "自己",
        "同学",
        "大家",
        "一起",
        "可以",
        "有没有",
        "这个",
        "那个",
        "怎么",
        "一个",
        "什么",
        "我们",
        "这里",
        "一些",
        "已经",
        "需要",
        "分享",
        "一套",
        "还有",
        "最近",
        "这周",
        "一份",
        "两位",
        "安排",
    }
    return extractor


def refresh_keywords(post):
    text = f"{post.title} {post.title} {post.body}"
    ranked = _extractor(current_app.instance_path).extract_tags(text, topK=20)
    words = [
        w
        for w in ranked
        if re.fullmatch(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z0-9]{1,14}", w)
    ]
    for i, letter in enumerate("ABCDE"):
        setattr(post, "key" + letter, words[i] if i < len(words) else None)
