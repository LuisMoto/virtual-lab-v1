using UnityEngine;
using UnityEngine.SceneManagement;

/// <summary>
/// Single entry point for scene navigation and for the state of the selected experiment.
/// UI scripts call its public methods instead of <see cref="SceneManager"/> directly.
/// </summary>
public class SceneController : MonoBehaviour
{
    public enum ExperimentScene
    {
        Intro,
        DosDetectores,
        TresDetectores
    }

    // Scene asset names. This is the only place they should be hardcoded.
    private const string SceneNameIntro = "Scene_1Intro";
    private const string SceneNameDosDet = "Scene_DosDet";
    private const string SceneNameTresDet = "Scene_TresDet";

    private static SceneController _instance;

    /// <summary>
    /// Global access to the singleton. If no instance exists yet, a persistent GameObject
    /// holding one is created, so placing it in a scene is optional.
    /// </summary>
    public static SceneController Instance
    {
        get
        {
            if (_instance == null)
            {
                var go = new GameObject("SceneController");
                _instance = go.AddComponent<SceneController>();
                DontDestroyOnLoad(go);
            }
            return _instance;
        }
    }

    /// <summary>Experiment the user chose in the introductory dialogue.</summary>
    public ExperimentScene CurrentExperiment { get; private set; } = ExperimentScene.Intro;

    /// <summary>
    /// Number of detectors of the selected experiment (2 or 3). Intended as the single source
    /// of truth for the per-scene "expectedMode" field of <see cref="GrangierDataReader"/>.
    /// </summary>
    public int CurrentDetectorMode =>
        CurrentExperiment == ExperimentScene.TresDetectores ? 3 : 2;

    void Awake()
    {
        // A duplicate instance is destroyed to preserve the singleton.
        if (_instance != null && _instance != this)
        {
            Destroy(gameObject);
            return;
        }

        _instance = this;
        DontDestroyOnLoad(gameObject);
    }

    /// <summary>Loads the introduction and dialogue scene.</summary>
    public void LoadIntro()
    {
        CurrentExperiment = ExperimentScene.Intro;
        SceneManager.LoadScene(SceneNameIntro);
    }

    /// <summary>Loads the two-detector experiment.</summary>
    public void LoadDosDetectores()
    {
        CurrentExperiment = ExperimentScene.DosDetectores;
        SceneManager.LoadScene(SceneNameDosDet);
    }

    /// <summary>Loads the three-detector experiment.</summary>
    public void LoadTresDetectores()
    {
        CurrentExperiment = ExperimentScene.TresDetectores;
        SceneManager.LoadScene(SceneNameTresDet);
    }

}
