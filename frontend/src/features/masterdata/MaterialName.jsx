import { Link } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import { CAN_VIEW_MATERIALS } from './access.js';

/** The code and the name. item: anything with a material_id. The code opens the page, if they may. */
export default function MaterialName({ item }) {
  const { can } = useAuth();
  return (
    <>
      {can(...CAN_VIEW_MATERIALS) ? (
        <Link to={`/materials/${item.material_id}`} className="text-link">
          {item.material_code}
        </Link>
      ) : (
        <p className="font-medium">{item.material_code}</p>
      )}
      <p className="mt-0.5">{item.material_name}</p>
    </>
  );
}
