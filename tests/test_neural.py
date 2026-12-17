from test_core import c
from recommender import scores


def test_feedback_reverses_unseen_preferences():
    papers = {
        key: dict(title=title, categories=[cat], abstract="", authors=[])
        for key,title,cat in [
            ("a","Quantum photon entanglement","quant-ph"),
            ("b","Robot navigation planning","cs.RO"),
            ("x","Photon quantum optics","quant-ph"),
            ("y","Robot motion navigation","cs.RO"),
            ("z","Market equilibrium","econ.TH"),
        ]
    }
    assert scores(papers,{}) == {}
    for yes,no,first,second in [("a","b","x","y"),("b","a","y","x")]:
        state={"like":{yes:"1"},"hide":{no:"1"}}
        pred=scores(papers,state)
        assert pred[first]>pred[second]
        assert scores(papers,state)==pred
