using UnityEngine;
using UnityEngine.Serialization;

public class LaserSource : MonoBehaviour
{
    [FormerlySerializedAs("laserUV")]
    [SerializeField] private LineRenderer uvLaser;

    [FormerlySerializedAs("cristal")]
    [SerializeField] private BboCrystal crystal;

    private bool _isActive = false;

    void Start()
    {
        uvLaser.enabled = false;

        uvLaser.startWidth = 0.03f;
        uvLaser.endWidth = 0.03f;

        uvLaser.material = new Material(Shader.Find("Sprites/Default"));

        Color uv = new Color(0.6f, 0f, 1f);

        uvLaser.startColor = uv;
        uvLaser.endColor = uv;
    }

    /// <summary>Switches the laser off if it is on, and on if it is off.</summary>
    public void ToggleLaser()
    {
        if (_isActive) TurnOff();
        else TurnOn();
    }

    /// <summary>Turns the laser on and activates the BBO crystal it points at.</summary>
    public void TurnOn()
    {
        _isActive = true;
        uvLaser.enabled = true;

        uvLaser.SetPosition(0, transform.position);
        uvLaser.SetPosition(1, crystal.transform.position);

        crystal.ActivateCrystal();
    }

    /// <summary>Turns the laser off and deactivates the BBO crystal.</summary>
    public void TurnOff()
    {
        _isActive = false;
        uvLaser.enabled = false;

        crystal.DeactivateCrystal();
    }
}
