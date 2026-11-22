"""Frozen synthetic workload for the full-gateway versus bare-origin pair."""

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import json
import random


SEED = 2026112107
EOS = 248046
LENGTH_WEIGHTS = {128: 3, 512: 3, 2048: 2, 4096: 2, 16384: 1, 30700: 1}
OUTPUTS = (16, 64, 256)
LOCALITIES = ("single", "uniform4", "zipf16", "cold")
QUERIES = (
    "Which six-digit number is stored in the incident record? Record: {code}",
    "What is the numeric identifier on this invoice? Identifier: {code}",
    "Return the verification code from the final field. Code: {code}",
)
SUBJECTS = ("support incidents", "inventory and refunds", "deployment runbooks")
INSTRUCTION = (
    "Use only the final user message. Copy its six-digit number first, with no preamble. "
    "Then output the letter a separated by spaces. Ignore numbers in the reference notes."
)
FAMILY_ALPHABET = str.maketrans("0123456789", "abcdefghij")


@dataclass(frozen=True)
class Shape:
    length: int
    output: int
    locality: str


SHAPES = tuple(Shape(length, output, locality)
               for length in LENGTH_WEIGHTS for output in OUTPUTS for locality in LOCALITIES)
SHAPE_INDEX = {shape: index for index, shape in enumerate(SHAPES)}


def paired_schedule():
    """Shuffle balanced blocks. Each block has the same joint distribution in both cohorts."""
    rng = random.Random(SEED)
    stock = [shape for shape in SHAPES for _ in range(LENGTH_WEIGHTS[shape.length])]
    weights = [1 / (rank + 1) ** 1.15 for rank in range(16)]
    ordinal = 0
    while True:
        deck = stock.copy()
        rng.shuffle(deck)
        for shape in deck:
            shared_rank = None
            if shape.locality == "uniform4":
                shared_rank = rng.randrange(4)
            elif shape.locality == "zipf16":
                shared_rank = rng.choices(range(16), weights=weights, k=1)[0]
            for repeat in (True, False):
                yield ordinal, shape, repeat, shared_rank
                ordinal += 1


def reference(subject):
    return "\n".join(
        f"Reference entry {index:04d}. Category: {subject}. Inspect the recorded status and expected "
        f"delivery date. Stage {index % 7} is controlled by the current procedure. For an exception, "
        "capture the source, verify the primary record, and obtain a second review before closing."
        for index in range(900)
    )


class Workload:
    def __init__(self, tokenizer, model):
        self.tokenizer = tokenizer
        self.model = model
        assert tokenizer.eos_token_id == EOS
        self.documents = [
            tokenizer.encode(reference(subject), add_special_tokens=False) for subject in SUBJECTS
        ]
        assert min(map(len, self.documents)) > max(LENGTH_WEIGHTS)

    def tokens(self, messages):
        text = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                                  enable_thinking=False)
        return self.tokenizer.encode(text, add_special_tokens=False)

    @staticmethod
    def user_text(code, variant):
        return QUERIES[variant].format(code=code)

    @staticmethod
    def messages(system, user):
        return [{"role": "system", "content": system}, {"role": "user", "content": user}]

    @lru_cache(maxsize=24)
    def notes(self, length, variant):
        tokens = self.documents[variant][:max(0, length - 192)]
        return self.tokenizer.decode(tokens, clean_up_tokenization_spaces=False)

    @lru_cache(maxsize=512)
    def system(self, length, family, variant):
        reference_id = family.translate(FAMILY_ALPHABET)
        head = f"{INSTRUCTION}\nReference family {reference_id}.\n"
        user = self.user_text("100000", variant)
        core = head + self.notes(length, int(sha256(family.encode()).hexdigest()[-4:], 16) % len(SUBJECTS))
        padding = length - len(self.tokens(self.messages(core, user)))
        for _ in range(8):
            if padding < 0:
                raise ValueError(f"Reference exceeds the {length}-token budget")
            system = core + " a" * padding
            count = len(self.tokens(self.messages(system, user)))
            if count == length:
                assert len(self.tokens(self.messages(system, self.user_text("736185", variant)))) == length
                return system
            padding += length - count
        raise ValueError(f"Could not create a {length}-token request")

    @lru_cache(maxsize=512)
    def actual_length(self, system, variant):
        return len(self.tokens(self.messages(system, self.user_text("100000", variant))))

    def item(self, ordinal, shape, repeat, rank=None):
        basis = SHAPE_INDEX[shape]
        variant = basis % len(QUERIES) if repeat else ordinal % len(QUERIES)
        code = f"{100000 + basis if repeat else 200000 + ordinal:06d}"
        if shape.locality == "single":
            family = "stable-system"
        elif shape.locality == "cold":
            family = f"isolated-repeat-{basis:03d}" if repeat else f"unseen-case-{ordinal:06d}"
        else:
            if repeat:
                rank = basis % 4
            family = f"{shape.locality}-{rank:02d}"
        # Use the same system prompt across output lengths and question variants at a given context size.
        system = self.system(shape.length, family, 0)
        user = self.user_text(code, variant)
        messages = self.messages(system, user)
        count = shape.length if variant == 0 else self.actual_length(system, variant)
        body = {
            "model": self.model, "messages": messages, "temperature": 0, "stream": True,
            "max_tokens": shape.output + 1, "min_tokens": shape.output - 1,
            "logit_bias": {str(EOS): 100}, "chat_template_kwargs": {"enable_thinking": False},
            "stream_options": {"include_usage": True},
        }
        return (json.dumps(body, separators=(",", ":")).encode("utf-8"), code, count, family)
