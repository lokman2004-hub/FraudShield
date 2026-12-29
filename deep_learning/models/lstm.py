import torch
from torch import nn


class ModeleLSTM(nn.Module):
    def __init__(self, nombre_variables, taille_cachee=32):
        super().__init__()
        self.lstm = nn.LSTM(
            input_size=nombre_variables,
            hidden_size=taille_cachee,
            batch_first=True,
        )
        self.classifieur = nn.Linear(taille_cachee, 1)

    def forward(self, sequences, longueurs):
        representations, _ = self.lstm(sequences)

        # Récupérer la dernière transaction réelle de chaque séquence
        lignes = torch.arange(sequences.size(0), device=sequences.device)
        positions_cibles = longueurs.to(sequences.device) - 1
        representations_cibles = representations[lignes, positions_cibles]

        return self.classifieur(representations_cibles).squeeze(-1)
