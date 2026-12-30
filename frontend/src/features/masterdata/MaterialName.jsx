import { Link } from 'react-router';

/** The code, linked to the material's page, and the name. item: anything with a material_id. */
export default function MaterialName({ item }) {
  return (
    <>
      <Link to={`/materials/${item.material_id}`} className="text-link">
        {item.material_code}
      </Link>
      <p className="mt-0.5">{item.material_name}</p>
    </>
  );
}
