"""Run the previous frozen scorers with a different input directory, in a fresh process."""

import os
import research.offline.offline_blind_fit as fit
import research.offline.offline_blind_predict as predict
from research.offline.offline_unseen_fetch import D, exclude, norm, normalized
from research.offline.offline_youtube_topics_fetch import KEY, get_topics
from research.offline.offline_joint_compare import read, save
from research.offline.offline_video_leaf_fit import features


def checked_features(train, blocks, api, prev):
    if "blind" in blocks:
        meta = read(D / "meta.json")
        pool = read(D / "pool.json")
        channels = {m["channel"] for m in meta.values()}
        known, authors, seen, titles = exclusions
        assert not channels & (known | set(api["channels"]))
        assert not set(pool) & seen and all(
            normalized(r) not in titles and norm(r[1]) not in authors for r in pool.values()
        )
        path = D / "channel_topics.json"
        if not path.exists():
            save(path, get_topics("channels", sorted(channels), KEY.read_text().strip()))
        api["channels"].update(read(path))
    return features(train, blocks, api, prev)


if __name__ == "__main__":
    os.umask(0o077)
    assert not (D / "labels.json").exists()
    exclusions = exclude()
    fit.D = predict.D = D
    fit.features = checked_features
    fit.main()
    predict.main()
