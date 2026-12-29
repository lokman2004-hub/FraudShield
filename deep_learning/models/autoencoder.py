from torch import nn


class Autoencodeur(nn.Module):
    def __init__(self, nombre_variables):
        super().__init__()
        self.encodeur = nn.Sequential(
            nn.Linear(nombre_variables, 8),
            nn.ReLU(),
            nn.Linear(8, 4),
        )
        self.decodeur = nn.Sequential(
            nn.Linear(4, 8),
            nn.ReLU(),
            nn.Linear(8, nombre_variables),
        )

    def forward(self, x):
        return self.decodeur(self.encodeur(x))
