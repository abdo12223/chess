"""Class labels of the piece classifier, shared by training and inference.

The order matters. ``torchvision.datasets.ImageFolder`` numbers the classes by
sorting the folder names in ``data/``, so output neuron ``i`` of the model
means ``CLASS_NAMES[i]``.

The names are the same strings that ``BoardStateBuilder.piece_mapping`` expects:
black pieces have a lowercase letter, white pieces an uppercase one (the same
letters FEN uses).

Do not reorder or rename them without retraining the model.
"""

CLASS_NAMES = (
    "b_b", "b_k", "b_n", "b_p", "b_q", "b_r",  # black: bishop, king, knight, pawn, queen, rook
    "empty",
    "w_B", "w_K", "w_N", "w_P", "w_Q", "w_R",  # white: Bishop, King, kNight, Pawn, Queen, Rook
)

NUM_CLASSES = len(CLASS_NAMES)
