import Button from '../../components/Button.jsx';

/** Questions that are asked with one click. */
export default function Examples({ questions, onAsk, isDisabled }) {
  return (
    <ul className="grid max-w-4xl gap-x-10 gap-y-3 md:grid-cols-2">
      {questions.map((question) => (
        <li key={question}>
          <Button look="text" className="text-left" disabled={isDisabled} onClick={() => onAsk(question)}>
            {question}
          </Button>
        </li>
      ))}
    </ul>
  );
}
