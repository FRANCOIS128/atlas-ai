"""Code revisions allowed to replay historical evidence offline."""

from evaluation.protocol import frozen

# A reader may replay sealed records on the bilingual API. Never substitute
# this fingerprint for the original product in a new frozen inference run.
I18N_PRODUCT = "f5701d1de9d8cea31532ad802c515e00f94dc5fd2d6922151551816f2fa97b83"


def replay_source(source):
    return source in (frozen()["product_hash"], I18N_PRODUCT)
