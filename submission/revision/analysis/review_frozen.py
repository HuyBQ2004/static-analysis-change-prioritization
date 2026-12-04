"""Vectorized implementation of the frozen 250-step model specification."""

from collections import Counter

import numpy as np


def fit(rows, features):
    examples = Counter(((1, *features(row)), row['futureChanges'] > 0) for row in rows)
    x = np.array([vector for vector, _ in examples])
    y = np.array([label for _, label in examples])
    counts = np.array(list(examples.values()))
    penalty = np.array([0, *([0.01]*(x.shape[1]-1))])
    weights = np.zeros(x.shape[1])
    for _ in range(250):
        eta = np.einsum('ij,j->i', x, weights)
        error = (1/(1+np.exp(-eta))-y)*counts
        weights -= 0.08*(np.einsum('ij,i->j', x, error)/len(rows)+penalty*weights)
    weights = tuple(weights.tolist())
    return lambda row: sum(v*w for v,w in zip((1,*features(row)),weights))
