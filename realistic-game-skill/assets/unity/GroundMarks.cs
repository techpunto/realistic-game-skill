using UnityEngine;

/// <summary>Skid marks, tyre tracks and footprints: one instanced draw, a ring in which the oldest mark makes room for the newest.
/// material: a transparent decal shader with GPU instancing on, ZWrite off and Offset -1,-1. Texture alpha is the shape of the mark.</summary>
public class GroundMarks : MonoBehaviour
{
    public Material material;
    public int most = 700;
    public float life = 40;
    Matrix4x4[] at, batch;
    float[] born;
    int next;
    Mesh quad;
    public int Count => Mathf.Min(next, most);
    void Awake()
    {
        at = new Matrix4x4[most];
        born = new float[most];
        batch = new Matrix4x4[Mathf.Min(most, 1023)];
        quad = new Mesh { name = "Mark", vertices = new[] { new Vector3(-.5f, 0, -.5f), new Vector3(-.5f, 0, .5f), new Vector3(.5f, 0, .5f), new Vector3(.5f, 0, -.5f) },
                          uv = new[] { Vector2.zero, Vector2.up, Vector2.one, Vector2.right }, normals = new[] { Vector3.up, Vector3.up, Vector3.up, Vector3.up }, triangles = new[] { 0, 1, 2, 0, 2, 3 } };
    }
    /// <summary>One mark on the ground. normal keeps it flat on slopes.</summary>
    public void Add(Vector3 p, Vector3 forward, Vector3 normal, float width, float length)
    {
        int i = next++ % most;
        at[i] = Matrix4x4.TRS(p + normal * .02f, Quaternion.LookRotation(Vector3.ProjectOnPlane(forward, normal), normal), new Vector3(width, 1, length));
        born[i] = Time.time;
    }
    void Update()
    {
        if (!material)
            return;
        var rp = new RenderParams(material) { worldBounds = new Bounds(Vector3.zero, Vector3.one * 10000), receiveShadows = true };
        int n = 0;
        for (int i = 0; i < Count; i++)
        {
            float left = 1 - (Time.time - born[i]) / life;
            if (left <= 0)
                continue;
            var m = at[i];
            float s = Mathf.Clamp01(left * 4); // shrinks away in its last quarter, so nothing pops
            m.SetColumn(0, m.GetColumn(0) * s);
            batch[n++] = m;
            if (n == batch.Length)
            {
                Graphics.RenderMeshInstanced(rp, quad, 0, batch, n);
                n = 0;
            }
        }
        if (n > 0)
            Graphics.RenderMeshInstanced(rp, quad, 0, batch, n);
    }
}
